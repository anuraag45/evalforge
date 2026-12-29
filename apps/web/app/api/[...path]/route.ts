import { NextRequest } from 'next/server';
import { forwardedClient } from '../../clientIp';
async function proxy(req:NextRequest,{params}:{params:Promise<{path:string[]}>}){
  const {path}=await params;
  if(path.some(p=>p==='..'||p.includes('/')))return new Response(null,{status:400});
  const url=(process.env.API_URL||'http://localhost:18090')+'/api/v1/'+path.map(encodeURIComponent).join('/')+req.nextUrl.search;
  try{
    const headers=new Headers({'Content-Type':'application/json'});
    const client=forwardedClient(req.headers); if(client) headers.set('x-evalforge-client-ip',client);
    const token=req.headers.get('authorization'); if(token) headers.set('authorization',token);
    const result=await fetch(url,{method:req.method,headers,body:['GET','HEAD'].includes(req.method)?undefined:await req.text(),cache:'no-store'});
    return new Response(result.body,{status:result.status,headers:{'content-type':result.headers.get('content-type')||'application/json'}});
  }catch{return Response.json({detail:'Evaluation API unavailable'},{status:503});}
}
export {proxy as GET,proxy as POST,proxy as PATCH,proxy as DELETE};