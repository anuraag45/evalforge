import {test,expect} from '@playwright/test';
test('real offline evaluation is inspectable',async({page},testInfo)=>{
 await page.goto('/');
 await page.getByLabel('Email address').fill('demo@evalforge.local');
 await page.getByLabel('Password').fill('EvalForge-demo-local-2026');
 await page.getByRole('button',{name:'Sign in'}).click();
 await expect(page.getByRole('heading',{name:'Overview'})).toBeVisible();
 await page.getByLabel('Project',{exact:true}).selectOption({label:'Evaluation lab'});
 await expect(page.getByRole('heading',{name:'Release readiness'})).toBeVisible();
 await expect(page.getByRole('button',{name:'Precision fixture',exact:true}).first()).toBeVisible();
 await page.screenshot({path:testInfo.outputPath('overview.png'),fullPage:true});
 await page.getByRole('button',{name:'Experiments',exact:true}).click();
 await page.getByRole('button',{name:'Precision fixture',exact:true}).first().click();
 await expect(page.getByText('80 successful')).toBeVisible();
 await page.getByRole('button',{name:'Regressions',exact:true}).click();
 await expect(page.getByText('pass',{exact:true}).first()).toBeVisible();
 await expect(page.getByText('fail',{exact:true}).first()).toBeVisible();
 await page.screenshot({path:testInfo.outputPath('regressions.png'),fullPage:true});
});