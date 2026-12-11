/* Open Food Facts product photos, served from Open Food Facts' public mirror on AWS (11/12/2026).
   The site stores photo addresses on images.openfoodfacts.org. That server hung for hours on 10/12 and still answers in
   3 to 4 s a photo. Open Food Facts publishes the same photos as open data on AWS ("openfoodfacts-images", data/<path>/
   <imgid>.400.jpg, fast), keyed by image id. Our map static/data/offimg/<3 digits>.json gives that id for 147,000 of
   our 158,000 products with a photo (built from the Open Food Facts parquet export, ODbL). For the others, the id is
   read from the Open Food Facts product API (CORS open, rate limited) only when the main server fails or hangs.
   Same photos, same licence (CC BY-SA, credited in the footer); nothing is copied to our servers. */
(function(){
  var HOST = 'https://images.openfoodfacts.org/images/products/';
  var MIRROR = 'https://openfoodfacts-images.s3.eu-west-3.amazonaws.com/data/';
  var API = 'https://world.openfoodfacts.org/api/v2/product/';
  var CACHE = 'sp-offimg-';
  var origFail = window.spFail;          /* sp.js placeholder (sp.js runs before this deferred script) */

  function parse(src){
    if(!src || src.indexOf(HOST) !== 0) return null;
    var m = src.slice(HOST.length).match(/^([0-9/]+)\/([a-z_]+?)(?:\.\d+)?\.(?:\d+|full)\.jpg/i);
    if(!m) return null;
    return {path: m[1], code: m[1].replace(/\//g, ''), key: m[2], src: src};
  }
  var shards = {};
  function shard(code){
    var s = code.slice(0, 3);
    if(!shards[s]) shards[s] = fetch('/static/data/offimg/' + s + '.json?v=1').then(function(r){ return r.ok ? r.json() : {}; })
      .catch(function(){ return {}; });
    return shards[s];
  }
  /* the API, only for a product missing from the map whose photo failed: 3 calls at a time */
  var queue = [], busy = 0, mem = {};
  function api(p, cb){
    if(mem[p.code] !== undefined) return cb(mem[p.code]);
    try { var v = sessionStorage.getItem(CACHE + p.code); if(v) return cb(mem[p.code] = v); } catch(e) {}
    queue.push([p, cb]); pump();
  }
  function pump(){
    while(busy < 3 && queue.length){
      var job = queue.shift();
      busy++;
      (function(p, cb){
        fetch(API + p.code + '.json?fields=images', {mode: 'cors'}).then(function(r){ return r.ok ? r.json() : null; })
          .catch(function(){ return null; }).then(function(j){
            busy--;
            var im = j && j.product && j.product.images, id = null;
            if(im){
              var k = im[p.key] ? p.key : Object.keys(im).filter(function(x){ return /^front/.test(x); })[0];
              if(k && im[k] && im[k].imgid) id = im[k].imgid;
            }
            var url = id ? MIRROR + p.path + '/' + id + '.400.jpg' : '';
            mem[p.code] = url;
            try { if(url) sessionStorage.setItem(CACHE + p.code, url); } catch(e) {}
            cb(url);
            pump();
          });
      })(job[0], job[1]);
    }
  }
  function fail(img){ if(img.parentNode && origFail) origFail(img); }

  /* every Open Food Facts photo goes to the mirror when the map knows it */
  function route(img){
    if(img.dataset.offimg) return;
    var p = parse(img.getAttribute('src'));
    if(!p) return;
    img.dataset.offimg = 'map';
    shard(p.code).then(function(m){
      if(m && m[p.code]) img.src = MIRROR + p.path + '/' + m[p.code] + '.400.jpg';
      else img.dataset.offimg = 'main';            /* not in the map: keep the main server */
    });
  }
  /* a failed photo: the mirror (map, then API) before the usual placeholder; a failed mirror photo: the main server */
  window.spFail = function(el){
    if(!el || el.tagName !== 'IMG') return origFail && origFail(el);
    var st = el.dataset.offimg, p = parse(el.dataset.offsrc || el.getAttribute('src'));
    if(st === 'map' && el.src.indexOf(MIRROR) === 0 && el.dataset.offsrc) { el.dataset.offimg = 'last'; el.src = el.dataset.offsrc; return; }
    if(p && st !== 'api' && st !== 'last'){
      el.dataset.offimg = 'api';
      return api(p, function(url){ if(url) el.src = url; else fail(el); });
    }
    fail(el);
  };
  function remember(img){ if(!img.dataset.offsrc && parse(img.getAttribute('src'))) img.dataset.offsrc = img.getAttribute('src'); }
  function sweep(root){
    var imgs = (root || document).querySelectorAll('img[src^="' + HOST + '"]:not([data-offimg])');
    for(var i = 0; i < imgs.length; i++) { remember(imgs[i]); route(imgs[i]); }
  }
  /* a photo still loading after 6 s from the main server (hung server): try the API path */
  setInterval(function(){
    var imgs = document.querySelectorAll('img[data-offimg="main"]');
    for(var i = 0; i < imgs.length; i++){
      var im = imgs[i];
      if(im.complete) { im.dataset.offimg = 'done'; continue; }
      if(!im.dataset.t0) { im.dataset.t0 = Date.now(); continue; }
      if(Date.now() - im.dataset.t0 > 6000) window.spFail(im);
    }
  }, 2000);
  function start(){
    sweep();
    new MutationObserver(function(ms){
      for(var i = 0; i < ms.length; i++){
        if(ms[i].type === 'attributes') { var t = ms[i].target; if(t.tagName === 'IMG' && !t.dataset.offimg && parse(t.getAttribute('src'))) { remember(t); route(t); } continue; }
        for(var j = 0; j < ms[i].addedNodes.length; j++){
          var n = ms[i].addedNodes[j];
          if(n.nodeType !== 1) continue;
          if(n.tagName === 'IMG') { if(parse(n.getAttribute('src'))) { remember(n); route(n); } }
          else if(n.querySelectorAll) sweep(n);
        }
      }
    }).observe(document.documentElement, {childList: true, subtree: true, attributes: true, attributeFilter: ['src']});
  }
  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
