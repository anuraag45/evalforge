export type Row={id:string;name?:string;created_at?:string;[key:string]:unknown};
export type Page<T>={items:T[];total:number;offset:number;limit:number};
export type Statistic={mean:number|null;median:number|null;p95:number|null;sum:number|null;count:number;distribution:number[]};
export type Run=Row&{name:string;status:string;total:number;progress:{success:number;failed:number;pending:number;skipped?:number};config:{settings:{provider:{kind:string;model:string};rubrics?:Record<string,{name:string;number:number}>}};metrics:Record<string,Statistic>;notes:string};
export async function api<T>(path:string,token:string,method='GET',data?:unknown):Promise<T>{
 const res=await fetch('/api'+path,{method,headers:{'Content-Type':'application/json',Authorization:'Bearer '+token},body:data===undefined?undefined:JSON.stringify(data)});
 const value=await res.json();
 if(!res.ok) throw new Error(typeof value.detail==='string'?value.detail:JSON.stringify(value.detail||value));
 return value as T;
}
export function download(name:string,data:unknown){const a=document.createElement('a');const u=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.href=u;a.download=name;a.click();URL.revokeObjectURL(u)}
export function fmt(n:number|null|undefined,d=2){return n==null?'—':n.toFixed(d);}

export function metricLabel(run:Run,name:string){const rubric=run.config.settings.rubrics?.[name];return rubric?rubric.name+' · v'+rubric.number:name.replaceAll('_',' ');}
