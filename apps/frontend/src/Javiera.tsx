import JavieraStudio from "./JavieraStudio";

export default function Javiera({configuration, onBack,siteId,canIssue=true,canFormats=true,allowWorksiteCreate=true,showReturn=true}:{
  siteId?:string; configuration?:boolean; onBack?:()=>void; onConfig?:()=>void; canIssue?:boolean; canFormats?:boolean; allowWorksiteCreate?:boolean; showReturn?:boolean
}){
  return <JavieraStudio siteId={siteId} key={configuration?"formats":"documents"}
    initialView={configuration&&canFormats?"formats":"select"} canIssue={canIssue} canFormats={canFormats} allowWorksiteCreate={allowWorksiteCreate} showReturn={showReturn}
    onBack={onBack||(()=>window.history.back())}/>;
}
