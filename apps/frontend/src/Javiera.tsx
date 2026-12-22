import JavieraStudio from "./JavieraStudio";

export default function Javiera({configuration, onBack}:{
  configuration?:boolean; onBack?:()=>void; onConfig?:()=>void
}){
  return <JavieraStudio key={configuration?"formats":"documents"}
    initialView={configuration?"formats":"select"}
    onBack={onBack||(()=>window.history.back())}/>;
}
