import {describe,it,expect} from 'vitest';
import {forwardedClient} from './clientIp';
const h=(o:Record<string,string>)=>({get:(k:string)=>o[k]??null});
describe('forwardedClient',()=>{
  it('uses the address appended by the nearest proxy, not a client-supplied prefix',()=>expect(forwardedClient(h({'x-forwarded-for':'6.6.6.6, 203.0.113.9'}))).toBe('203.0.113.9'));
  it('falls back to x-real-ip',()=>expect(forwardedClient(h({'x-real-ip':'198.51.100.2'}))).toBe('198.51.100.2'));
  it('returns null when no proxy header exists',()=>expect(forwardedClient(h({}))).toBeNull());
});
