import {describe,it,expect,vi,afterEach} from 'vitest';
import {NextRequest} from 'next/server';
import {POST} from './route';
afterEach(()=>vi.unstubAllGlobals());
async function send(headers:Record<string,string>){
  const fetchMock=vi.fn(async()=>new Response('{}',{status:200,headers:{'content-type':'application/json'}}));
  vi.stubGlobal('fetch',fetchMock);
  const req=new NextRequest('http://localhost:3000/api/auth/login',{method:'POST',headers,body:'{}'});
  const res=await POST(req,{params:Promise.resolve({path:['auth','login']})});
  expect(res.status).toBe(200);
  const calls=fetchMock.mock.calls as unknown as [string,RequestInit][];
  return new Headers(calls[0][1].headers);
}
describe('web proxy route',()=>{
  it('forwards the received X-Forwarded-For chain to the API unchanged',async()=>{
    expect((await send({'x-forwarded-for':'6.6.6.6, 203.0.113.9'})).get('x-forwarded-for')).toBe('6.6.6.6, 203.0.113.9');
  });
  it('does not turn a caller-set X-Real-IP into a forwarded chain',async()=>{
    const out=await send({'x-real-ip':'198.51.100.2'});
    expect(out.get('x-forwarded-for')).toBeNull();
    expect(out.get('x-real-ip')).toBeNull();
  });
  it('sends no forwarded header when the request has none',async()=>{
    expect((await send({})).get('x-forwarded-for')).toBeNull();
  });
});
