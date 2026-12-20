import {test,expect} from '@playwright/test';
test('cancels a real active run from browser and exports terminal evidence',async({page,request})=>{
 const register=await request.post('/api/auth/register',{data:{email:'cancel-'+Date.now()+'@example.test',password:'Browser-test-password-2026'}});
 expect(register.status()).toBe(201);
 const auth=await register.json();
 const headers={Authorization:'Bearer '+auth.token};
 const projects=await request.get('/api/workspaces/'+auth.workspace_id+'/projects',{headers});
 const pid=(await projects.json()).items[0].id;
 const prefix='/api/projects/'+pid;
 async function post(path:string,data:unknown){
   const r=await request.post(prefix+path,{headers,data});expect(r.ok()).toBeTruthy();return r.json();
 }
 const dataset=await post('/datasets',{name:'Cancellation test'});
 const version=await post('/datasets/'+dataset.id+'/versions',{cases:Array.from({length:700},(_,i)=>({id:String(i),input:'question',reference_answer:'answer'}))});
 const prompt=await post('/prompts',{name:'Cancellation prompt'});
 const pv=await post('/prompts/'+prompt.id+'/versions',{template:'{{question}}'});
 const provider=await post('/providers',{name:'Cancellation fixture',kind:'fixture',model:'fixture-precise'});
 await page.addInitScript(token=>sessionStorage.setItem('ef-token',token),auth.token);
 await page.goto('/');
 await expect(page.getByRole('heading',{name:'Overview',exact:true})).toBeVisible();
 await page.getByRole('button',{name:'Experiments',exact:true}).click();
 const run=await post('/runs',{name:'Browser cancellation',dataset_version_id:version.id,prompt_version_id:pv.id,provider_id:provider.id,metrics:['exact_match'],max_requests:700,concurrency:1});
 await page.getByRole('button',{name:'Browser cancellation',exact:true}).click({timeout:15000});
 await page.getByRole('button',{name:'Cancel',exact:true}).click({timeout:15000});
 await expect(page.getByText('cancelled',{exact:true}).first()).toBeVisible({timeout:20000});
 await expect.poll(async()=>{const r=await request.get(prefix+'/runs/'+run.id,{headers});return (await r.json()).progress.skipped}).toBeGreaterThan(0);
 const downloading=page.waitForEvent('download');
 await page.getByRole('button',{name:'Export results'}).click();
 expect((await downloading).suggestedFilename()).toBe('results.json');
});
