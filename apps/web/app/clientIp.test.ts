import {describe,it,expect} from 'vitest';
import {forwardedChain} from './clientIp';
const h=(o:Record<string,string>)=>({get:(k:string)=>o[k]??null});
describe('forwardedChain',()=>{
  it('passes the whole chain on so the API can count trusted hops from the right',()=>expect(forwardedChain(h({'x-forwarded-for':'6.6.6.6, 203.0.113.9 ,10.0.0.2'}))).toBe('6.6.6.6, 203.0.113.9, 10.0.0.2'));
  it('does not pick a single entry, so a client-supplied prefix stays at the left for the API to discard',()=>expect(forwardedChain(h({'x-forwarded-for':'6.6.6.6, 203.0.113.9'}))).toContain('203.0.113.9'));
  it('ignores x-real-ip, which a caller can set',()=>expect(forwardedChain(h({'x-real-ip':'198.51.100.2'}))).toBeNull());
  it('ignores x-real-ip even when a chain exists',()=>expect(forwardedChain(h({'x-forwarded-for':'203.0.113.9','x-real-ip':'198.51.100.2'}))).toBe('203.0.113.9'));
  it('returns null when no proxy header exists',()=>expect(forwardedChain(h({}))).toBeNull());
});
