import {test,expect,Page} from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';

const sections=['Overview','Projects','Datasets','Models','Prompts','Experiments','Comparisons','RAG Evaluation','Agent Traces','Regressions','Settings'];
const widths=[375,768,1440];

async function pageOverflow(page:Page){
 return page.evaluate(()=>{
  const limit=document.documentElement.clientWidth+1;
  const clipped=(el:Element)=>{for(let p=el.parentElement;p;p=p.parentElement){const x=getComputedStyle(p).overflowX;if(x==='auto'||x==='scroll'||x==='hidden')return true}return false};
  const offenders=Array.from(document.body.querySelectorAll('*')).filter(el=>{const r=el.getBoundingClientRect();return r.width>0&&r.right>limit&&!clipped(el)&&getComputedStyle(el).position!=='fixed'}).map(el=>el.tagName.toLowerCase()+'.'+String((el as HTMLElement).className).slice(0,40));
  return {page:document.documentElement.scrollWidth-document.documentElement.clientWidth,offenders:offenders.slice(0,5)};
 });
}
async function expectAccessible(page:Page,label:string){
 const result=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21a','wcag21aa']).analyze();
 const summary=result.violations.map(v=>v.id+' ('+v.nodes.length+'): '+v.nodes.slice(0,2).map(n=>n.target.join(' ')).join(' | '));
 expect(summary,label+' accessibility violations').toEqual([]);
}
async function signIn(page:Page){
 await page.goto('/');
 await page.getByLabel('Email address').fill('demo@evalforge.local');
 await page.getByLabel('Password').fill('EvalForge-demo-local-2026');
 await page.getByRole('button',{name:'Sign in'}).click();
 await expect(page.getByRole('heading',{name:'Overview',level:1})).toBeVisible();
 await page.getByLabel('Project',{exact:true}).selectOption({label:'Evaluation lab'});
}

for(const width of widths){
 test(`login screen is accessible and does not overflow at ${width}px`,async({page})=>{
  await page.setViewportSize({width,height:800});
  await page.goto('/');
  await expect(page.getByLabel('Email address')).toHaveAttribute('autocomplete','username');
  await expect(page.getByLabel('Password')).toHaveAttribute('autocomplete','current-password');
  expect(await pageOverflow(page)).toEqual({page:0,offenders:[]});
  await expectAccessible(page,'login');
 });

 test(`every section is accessible, labelled and does not overflow at ${width}px`,async({page})=>{
  test.setTimeout(120000);
  await page.setViewportSize({width,height:800});
  await signIn(page);
  for(const section of sections){
   await page.getByRole('navigation',{name:'Sections'}).getByRole('button',{name:section,exact:true}).click();
   await expect(page.getByRole('heading',{name:section,exact:true,level:1})).toBeVisible();
   await expect(page.getByText('Loading workspace…')).toHaveCount(0);
   const unnamed=await page.evaluate(()=>Array.from(document.querySelectorAll('input,select,textarea')).filter(el=>!(el as HTMLInputElement).labels?.length&&!el.getAttribute('aria-label')&&!el.getAttribute('aria-labelledby')).map(el=>el.outerHTML.slice(0,80)));
   expect(unnamed,section+' form controls without a label').toEqual([]);
   expect(await pageOverflow(page),section+' overflow').toEqual({page:0,offenders:[]});
   await expectAccessible(page,section);
  }
 });
}

test('experiment wizard dialog is labelled and accessible at 375px',async({page})=>{
 await page.setViewportSize({width:375,height:800});
 await signIn(page);
 await page.getByRole('button',{name:'New experiment'}).click();
 const dialog=page.getByRole('dialog',{name:'New experiment'});
 await expect(dialog).toBeVisible();
 expect((await pageOverflow(page)).page).toBe(0);
 const result=await new AxeBuilder({page}).include('[role=dialog]').withTags(['wcag2a','wcag2aa']).analyze();
 expect(result.violations.map(v=>v.id)).toEqual([]);
});

test('keyboard: skip link comes first and focus is always visible',async({page})=>{
 await page.setViewportSize({width:1440,height:900});
 await signIn(page);
 await page.goto('/');
 await expect(page.getByRole('heading',{name:'Overview',level:1})).toBeVisible();
 await page.evaluate(()=>{document.body.tabIndex=-1;document.body.focus();document.body.removeAttribute('tabindex')});
 await page.keyboard.press('Tab');
 const skip=page.getByRole('link',{name:'Skip to content'});
 await expect(skip).toBeFocused();
 await page.keyboard.press('Enter');
 await expect(page.locator('#main')).toBeInViewport();
 for(let i=0;i<5;i++){
  await page.keyboard.press('Tab');
  const outline=await page.evaluate(()=>{const s=getComputedStyle(document.activeElement as Element);return {style:s.outlineStyle,width:parseFloat(s.outlineWidth)}});
  expect(outline.style,'tab '+i+' '+await page.evaluate(()=>(document.activeElement as HTMLElement).outerHTML.slice(0,60))).not.toBe('none');
  expect(outline.width).toBeGreaterThanOrEqual(2);
 }
});

test('empty account shows guidance and unavailable metrics without fake units',async({page})=>{
 await page.setViewportSize({width:375,height:800});
 await page.goto('/');
 await page.getByLabel('Email address').fill('ui-empty-'+Date.now()+'@example.test');
 await page.getByLabel('Password').fill('Ui-empty-password-2026');
 await page.getByRole('button',{name:'Create account'}).click();
 await expect(page.getByRole('heading',{name:'Overview',level:1})).toBeVisible();
 await expect(page.getByText('Average latency: Not available')).toBeVisible();
 await expect(page.getByText('Estimated cost: Not available')).toBeVisible();
 await expect(page.getByText(/ — ms|— USD/)).toHaveCount(0);
 await page.getByRole('navigation',{name:'Sections'}).getByRole('button',{name:'Projects',exact:true}).click();
 await page.getByLabel('Workspace name').fill('Feedback workspace');
 await page.getByRole('button',{name:'Create',exact:true}).first().click();
 await expect(page.getByRole('status').filter({hasText:'Saved'})).toBeVisible();
 await expectAccessible(page,'empty projects');
});

test('login gives busy feedback while signing in',async({page})=>{
 await page.route('**/api/auth/login',async route=>{await new Promise(r=>setTimeout(r,800));await route.continue()});
 await page.goto('/');
 await page.getByLabel('Email address').fill('demo@evalforge.local');
 await page.getByLabel('Password').fill('EvalForge-demo-local-2026');
 await page.getByRole('button',{name:'Sign in'}).click();
 await expect(page.getByRole('button',{name:'Signing in…'})).toBeDisabled();
 await expect(page.getByRole('heading',{name:'Overview',level:1})).toBeVisible();
});
