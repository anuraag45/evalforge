import {test,expect} from '@playwright/test';
test('inspect every workspace section and responsive themes',async({page,request},testInfo)=>{
 const response=await request.get('/api/workspaces');
 expect(response.status()).toBe(401);
 const errors:string[]=[];
 page.on('pageerror',error=>errors.push(error.message));
 await page.goto('/');
 await page.getByLabel('Email address').fill('demo@evalforge.local');
 await page.getByLabel('Password').fill('incorrect-password');
 await page.getByRole('button',{name:'Sign in'}).click();
 await expect(page.getByText('Error: Invalid credentials',{exact:true})).toBeVisible();
 await page.getByLabel('Password').fill('EvalForge-demo-local-2026');
 await page.getByRole('button',{name:'Sign in'}).click();
 await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
 await page.getByLabel('Project',{exact:true}).selectOption({label:'Evaluation lab'});
 const pages=['Overview','Projects','Datasets','Models','Prompts','Experiments','Comparisons','RAG Evaluation','Agent Traces','Regressions','Settings'];
 for(const section of pages){
   await page.getByRole('navigation').getByRole('button',{name:section,exact:true}).click();
   await expect(page.getByRole('heading',{name:section,exact:true,level:1})).toBeVisible();
   await expect(page.getByRole('navigation').getByRole('button',{name:section,exact:true})).toHaveAttribute('aria-current','page');
 }
 await page.getByRole('button',{name:'RAG Evaluation',exact:true}).click();
 await page.getByRole('button',{name:'Missing evidence',exact:true}).first().click();
 await expect(page.getByRole('heading',{name:'Trace evidence'})).toBeVisible();
 await page.screenshot({path:testInfo.outputPath('rag-evidence.png'),fullPage:true});
 await page.getByRole('button',{name:'Agent Traces',exact:true}).click();
 await page.getByRole('button',{name:'Refund support agent · simulated',exact:true}).first().click();
 await expect(page.getByText('Refund assistant',{exact:false}).first()).toBeVisible();
 await page.screenshot({path:testInfo.outputPath('agent-trace.png'),fullPage:true});
 await page.getByRole('button',{name:'Dark theme'}).click();
 await expect(page.locator('.shell')).toHaveClass(/dark/);
 await page.setViewportSize({width:390,height:844});
 for(const section of pages){
   await page.getByRole('navigation').getByRole('button',{name:section,exact:true}).click();
   await expect(page.getByRole('heading',{name:section,exact:true,level:1})).toBeVisible();
   const width=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,client:document.documentElement.clientWidth}));
   expect(width.scroll).toBeLessThanOrEqual(width.client+2);
 }
 await page.getByRole('button',{name:'Overview',exact:true}).click();
 await page.screenshot({path:testInfo.outputPath('mobile-dark.png'),fullPage:true});
 await page.getByRole('button',{name:'New experiment'}).click();
 await page.keyboard.press('Escape');
 await expect(page.getByRole('dialog')).toHaveCount(0);
 await page.getByRole('button',{name:'Light theme'}).click();
 const token=await page.evaluate(()=>sessionStorage.getItem('ef-token'));
 await page.getByRole('button',{name:'Sign out'}).click();
 await expect(page.getByRole('heading',{name:'Welcome to EvalForge'})).toBeVisible();
 const revoked=await request.get('/api/workspaces',{headers:{Authorization:'Bearer '+token}});
 expect(revoked.status()).toBe(401);
 expect(errors).toEqual([]);
});
