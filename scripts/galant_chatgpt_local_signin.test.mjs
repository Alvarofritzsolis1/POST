import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createHash,generateKeyPairSync,sign} from 'node:crypto';
import {authorization,callback,validateIdToken,browserCommand} from './galant_chatgpt_local_signin.mjs';
const client='oaiapp_test',state='state-test',nonce='nonce-test',redirect='http://127.0.0.1:1455/auth/callback';
test('dynamic registration uses official endpoint and PKCE',()=>{
 const u=new URL(authorization({host:'urn:uuid:test',state,nonce,verifier:'test-verifier',redirect}));
 assert.equal(u.origin,'https://auth.openai.com');assert.equal(u.searchParams.get('client_id'),'dynamic_agent_client');
 assert.equal(u.searchParams.get('code_challenge'),createHash('sha256').update('test-verifier').digest('base64url'));
 assert.equal(u.searchParams.get('redirect_uri'),redirect);
});
test('returning registration preserves issued client',()=>{
 const u=new URL(authorization({host:'urn:uuid:test',client,state,nonce,verifier:'test-verifier',redirect}));
 assert.equal(u.searchParams.get('client_id'),client);assert.equal(u.searchParams.has('agent_name_hint'),false);
});
test('callback rejects mismatched state, denial, duplicates and client substitution',()=>{
 for(const q of ['state=wrong&code=x&client_id=oaiapp_test','state=state-test&error=access_denied','state=state-test&state=state-test&code=x','state=state-test&code=x&client_id=oaiapp_other'])
  assert.throws(()=>callback(new URL(redirect+'?'+q),state,client));
 assert.deepEqual(callback(new URL(redirect+'?state=state-test&code=x&client_id=oaiapp_test'),state),{code:'x',client});
});
const {privateKey,publicKey}=generateKeyPairSync('rsa',{modulusLength:2048});
const jwk={...publicKey.export({format:'jwk'}),kid:'test',alg:'RS256',use:'sig'};
const enc=o=>Buffer.from(JSON.stringify(o)).toString('base64url');
function token(extra={}){
 const now=Math.floor(Date.now()/1000);
 const data=enc({alg:'RS256',kid:'test'})+'.'+enc({iss:'https://auth.openai.com',aud:client,sub:'test-user',iat:now,exp:now+60,nonce,...extra});
 return data+'.'+sign('RSA-SHA256',Buffer.from(data),privateKey).toString('base64url');
}
test('valid signed identity and account continuity',()=>{
 const expected=createHash('sha256').update('test-user').digest('base64url');
 assert.equal(validateIdToken(token(),[jwk],client,nonce,expected),expected);
 assert.throws(()=>validateIdToken(token({sub:'other'}),[jwk],client,nonce,expected));
});
test('reject invalid issuer, audience, expiry, nonce and keys',()=>{
 for(const extra of [{iss:'https://other.invalid'},{aud:'other'},{exp:0},{nonce:'wrong'}])
  assert.throws(()=>validateIdToken(token(extra),[jwk],client,nonce));
 assert.throws(()=>validateIdToken(token(),[],client,nonce));
 assert.throws(()=>validateIdToken(token(),[jwk,jwk],client,nonce));
});

test('browser launcher permits only the official HTTPS authorization endpoint',()=>{
 const url=authorization({host:'urn:uuid:test',state,nonce,verifier:'test-verifier',redirect});
 assert.deepEqual(browserCommand(url,'win32'),['rundll32.exe',['url.dll,FileProtocolHandler',url]]);
 assert.deepEqual(browserCommand(url,'darwin'),['/usr/bin/open',[url]]);
 assert.deepEqual(browserCommand(url,'linux'),['xdg-open',[url]]);
 for(const invalid of ['http://auth.openai.com/api/accounts/authorize','https://auth.openai.com.evil.invalid/api/accounts/authorize','https://auth.openai.com/other','https://user@auth.openai.com/api/accounts/authorize'])assert.throws(()=>browserCommand(invalid,'win32'));
});
