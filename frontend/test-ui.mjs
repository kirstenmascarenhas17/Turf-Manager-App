import { createServer } from 'vite'
import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import { runInNewContext } from 'node:vm'

const dist = path => readFileSync('dist/'+path)
const manifest = JSON.parse(dist('manifest.webmanifest'))
for (const icon of manifest.icons) {
  const png = dist(icon.src.slice(1))
  assert.equal(png.toString('ascii',1,4),'PNG')
  assert.equal(png.readUInt32BE(16)+'x'+png.readUInt32BE(20),icon.sizes)
}

const events = {}
const origin = 'http://localhost:8790'
const location = new URL(origin)
const cache = new Map()
const caches = {
  open: async () => ({addAll: urls => urls.forEach(path=>cache.set(path,dist(path.slice(1))))}),
  match: async key => cache.get(key),
}
runInNewContext(dist('sw.js').toString(),{
  self:{ location, addEventListener:(name,fn)=>{events[name]=fn} },
  caches, URL, fetch:async()=>{throw Error('offline')},
})
await new Promise((resolve,reject)=>events.install({waitUntil:task=>task.then(resolve,reject)}))
let response
const navigate = path => events.fetch({request:{method:'GET',mode:'navigate',url:origin+path},respondWith:task=>{response=task}})
navigate('/api/slots')
assert.equal(response,undefined)
navigate('/organizer')
assert.match((await response).toString(),/Reconnect/)
events.fetch({request:{method:'GET',mode:'no-cors',url:origin+'/icon-192.png'},respondWith:task=>{response=task}})
assert.deepEqual(await response,dist('icon-192.png'))
console.log('Manifest icons and offline navigation passed')

const render = (component,props) => renderToStaticMarkup(createElement(component,props))
globalThis.window = {location,addEventListener(){}}
globalThis.document = {documentElement:{dataset:{theme:'dark'}}}
globalThis.matchMedia = () => ({matches:false})
for (const lang of ['en','hi','mr']) {
  Object.defineProperty(globalThis,'localStorage',{configurable:true,value:{getItem:()=>lang}})
  const server = await createServer({server:{middlewareMode:true,hmr:false,watch:null},appType:'custom',optimizeDeps:{noDiscovery:true}})
  try {
    const {Calendar,Discovery,Skeleton,Preferences} = await server.ssrLoadModule('/src/Explore.jsx')
    const {Assistant, Coach, Picks, Forecast} = await server.ssrLoadModule('/src/Smart.jsx')
    const {classify} = await server.ssrLoadModule('/src/intents.js')
    for (const [query, intent] of [
      ['who hasn’t paid yet','unpaid'], ['who paid already','paid'], ['how much do I owe','mine'],
      ['how much have we collected','total'], ['when is my next game','next'], ['past matches','history'],
      ['what is the weather',null], ['मेरा हिस्सा','mine'], ['कोणाचे पैसे बाकी आहेत','unpaid'],
      ['how many spots are left','spots'], ['refund policy','cancel']
    ]) assert.equal(classify(query), intent, query)
    assert.ok(render(Assistant,{games:[]}).includes('class="ask"'))
    assert.ok(render(Picks,{date:'2027-01-02'}).includes('2027-01-02'))
    assert.ok(render(Forecast).includes('<button'))
    assert.ok(render(Coach,{game:{key:'game',count:0}}).includes('<h2'))
    const {t} = await server.ssrLoadModule('/src/locale.js')
    const {default:Profile} = await server.ssrLoadModule('/src/Profile.jsx')
    const {default:Invite} = await server.ssrLoadModule('/src/Invite.jsx')
    const {default:App} = await server.ssrLoadModule('/src/App.jsx')
    assert.equal(document.documentElement.lang,lang)
    const rows = [['open'],['open','held','blocked','confirmed'],['past']].flatMap((slots,i)=>
      slots.map(status=>({starts:Date.UTC(2027,0,i+1)/1000,status})))
    const grid = render(Calendar,{rows,date:'2027-01-02'})
    for (const state of ['Open','Limited selected','Closed']) assert.ok(grid.includes('day '+state))
    assert.ok(render(Discovery).includes('Harbour Football Park'))
    assert.match(render(App),/skeleton/)
    assert.match(render(Skeleton),/role="status"/)
    assert.ok(render(Preferences).includes(t('Light mode')))
    assert.ok(render(Profile,{account:null}).includes(t('Create a player account')))
    assert.ok(render(Invite,{game:{venue:'Five Yard',pitch:'A',starts:rows[0].starts,key:'match'}}).includes(t('Download PNG')))
    if(lang!=='en'){
      for(const file of ['App','Profile','Features','Invite','Explore']){
        const src=readFileSync('src/'+file+'.jsx','utf8')
        for (const [,key] of src.matchAll(/\bt\("([^"]+)"\)/g)) {
          if(!['Turf Manager','IST'].includes(key)) assert.notEqual(t(key),key)
        }
      }
    }
    console.log(lang,'component checks passed')
  } finally {await server.close()}
}
