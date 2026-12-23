import JavieraStudio from "./JavieraStudio";

export default function Javiera({configuration, onBack,siteId}:{
  siteId?:string; configuration?:boolean; onBack?:()=>void; onConfig?:()=>void
}){
  return <JavieraStudio siteId={siteId} key={configuration?"formats":"documents"}
    initialView={configuration?"formats":"select"}
    onBack={onBack||(()=>window.history.back())}/>;
}
