import {chromium} from 'playwright'
import path from 'node:path'
import {existsSync} from 'node:fs'
import {fileURLToPath} from 'node:url'

const dist = fileURLToPath(new URL('../dist',import.meta.url)).replace(/[\\/]$/, '')
const installed=path.join(process.env.USERPROFILE||'','AppData/Local/ms-playwright/chromium-1248/chrome-win64/chrome.exe')
const browser = await chromium.launchPersistentContext('', {
  headless:false,
  executablePath:process.env.CHROMIUM_PATH || (existsSync(installed)?installed:chromium.executablePath()),
  viewport:null,
  ignoreDefaultArgs:['--enable-automation'],
  args:['--start-maximized','--disable-extensions-except='+dist,'--load-extension='+dist]
})
try {
  const worker=browser.serviceWorkers()[0]||await browser.waitForEvent('serviceworker',{timeout:15000})
  const base='http://127.0.0.1:5000'
  const portal=browser.pages()[0]
  await portal.goto(base)
  await portal.getByLabel('Email',{exact:true}).fill('student@example.test')
  await portal.getByLabel('Password').fill('Demo-Portal-2026')
  await portal.getByRole('button',{name:'Sign in',exact:true}).click()
  await portal.getByText('Student records').waitFor()
  const dash=await browser.newPage()
  await dash.goto(new URL('dashboard.html',worker.url()).href)
  await dash.getByText('This browser',{exact:true}).waitFor()
  const inbox=await browser.newPage()
  await inbox.goto('http://127.0.0.1:8025/')
  await inbox.getByText('Test inbox',{exact:true}).waitFor()
  const scenarios=await browser.newPage()
  await scenarios.goto(base+'/scenarios')
  await scenarios.getByText('Low risk',{exact:true}).click()
  await scenarios.locator('output').filter({hasText:'Action completed'}).waitFor()
  console.log('Ready',worker.url(),await scenarios.locator('output').innerText())
} catch(error) {
  console.error(error.message)
  process.exitCode=1
}
await new Promise(resolve=>browser.once('close',resolve))
