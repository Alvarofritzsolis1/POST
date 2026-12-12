import test from "node:test";
import assert from "node:assert/strict";
import { createHealthHandler } from "../apps/frontend/api/galant-connectivity.js";
const cases = [
  ["healthy","preview","GET",200,"ok"],
  ["production disabled","production","GET",404,"ok"],
  ["unset environment",undefined,"GET",404,"ok"],
  ["POST blocked","preview","POST",405,"ok"],
  ["DELETE blocked","preview","DELETE",405,"ok"],
  ["wrong content type","preview","GET",502,"html"],
  ["wrong service","preview","GET",502,"wrong"],
  ["network error","preview","GET",502,"throw"],
  ["upstream error","preview","GET",502,"upstream"],
];
for (const [name,env,method,expected,kind] of cases) test(name,async()=>{
  let calls=0; const headers={};
  const res={setHeader(k,v){headers[k]=v;},status(code){this.code=code;return this;},json(body){this.body=body;return this;}};
  const handler=createHealthHandler(async(url,opts)=>{
    calls++;
    assert.equal(url,"https://galant.dpdns.org/api/v1/health");
    assert.equal(opts.method,"GET"); assert.equal(opts.credentials,"omit"); assert.equal(opts.redirect,"error");
    assert.deepEqual(opts.headers,{Accept:"application/json"});
    if(kind==="throw")throw Error("network");
    return {ok:kind!=="upstream",headers:{get:()=>kind==="html"?"text/html":"application/json"},json:async()=>({status:"ok",service:kind==="wrong"?"other":"galant-post-api",secret:"never-forward"})};
  },n=>{assert.equal(n,5000);return null;},{VERCEL_ENV:env});
  await handler({method,url:"/?target=evil",headers:{cookie:"secret",authorization:"secret"}},res);
  assert.equal(res.code,expected); assert.equal(headers["Cache-Control"],"no-store, private");
  assert.equal(JSON.stringify(res.body).includes("secret"),false);
  assert.equal(calls,env==="preview"&&method==="GET"?1:0);
});
