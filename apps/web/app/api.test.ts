import {describe,it,expect} from 'vitest';
import {fmt} from './api';
describe('metric formatting',()=>{it('distinguishes null and zero',()=>{expect(fmt(null)).toBe('—');expect(fmt(0)).toBe('0.00');expect(fmt(.666,1)).toBe('0.7')})});