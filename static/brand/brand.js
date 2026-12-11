/* Whopakit brand layer (11/12/2026): drawn icons placed on the views sp.js renders (eyebrows by i18n key, home
   counters, ring headers). Language independent: eyebrows carry data-eb="<i18n key>" (sp.js). */
(function(){
  var SPRITE = '/static/brand/icons.svg?v=1';
  function ic(n, cls){
    return '<svg class="b1i ' + (cls || '') + '" aria-hidden="true" focusable="false"><use href="' + SPRITE + '#b1-' + n + '"/></svg>';
  }
  var EB = {"door.pro_eb": "rappel", "insp.eyebrow": "verifie", "insp.sig_eb": "donnees", "insp.watch_eb": "alerte", "insp.all_eb": "usine", "door.video_eb": "verifie", "add.eyebrow": "ingredient", "algp.eyebrow": "allergene", "as.eyebrow": "verifie", "bp.eu_eyebrow": "pays", "bp.products_eyebrow": "carton", "bp.recalls_eyebrow": "rappel", "brands.eyebrow": "marque", "brands.per1000": "donnees", "bt.eyebrow": "allergene", "casc.next_eyebrow": "date", "cascade.eyebrow": "graphe", "cascades.eyebrow": "graphe", "chain.eyebrow": "graphe", "eu.eyebrow": "pays", "hero.eyebrow": "ovale", "mcp.eyebrow": "agent", "plant.products_eyebrow": "carton", "plants.eyebrow": "usine", "product.eyebrow": "scan", "product.made_eyebrow": "usine", "rec.eyebrow": "historique", "recall.sisters_eyebrow": "freres", "recalls.eyebrow": "rappel", "rg.eyebrow": "anneaux", "rg.wi_eyebrow": "historique", "scan.home_eyebrow": "scan", "search.eyebrow": "recherche", "why.eyebrow": "verifie", "why.own_eyebrow": "panier"};
  var COUNTERS = {Product: 'carton', Plant: 'usine', BrandFamily: 'marque', Country: 'pays'};
  var RINGS = ['scan', 'usine', 'ingredient', 'groupe'];
  function decorate(){
    var i, els;
    els = document.querySelectorAll('.eyebrow > i:first-child:not([data-b1])');
    for(i = 0; i < els.length; i++){
      var el = els[i], name = null;
      if(el.classList.contains('rec') || el.getAttribute('style')) name = 'rappel';
      else if(el.dataset.eb && EB[el.dataset.eb]) name = EB[el.dataset.eb];
      el.setAttribute('data-b1', '1');
      if(name) el.outerHTML = ic(name, 'b1-eb');
    }
    els = document.querySelectorAll('#counters .counter:not([data-b1])');
    for(i = 0; i < els.length; i++){
      var b = els[i].querySelector('b[data-k]');
      els[i].setAttribute('data-b1', '1');
      if(b && COUNTERS[b.dataset.k]) els[i].insertAdjacentHTML('afterbegin', ic(COUNTERS[b.dataset.k], 'b1-ct'));
    }
    els = document.querySelectorAll('.rg-h > .rg-n:not([data-b1])');
    for(i = 0; i < els.length; i++){
      var n = parseInt(els[i].textContent, 10);
      els[i].setAttribute('data-b1', '1');
      if(RINGS[n]) els[i].insertAdjacentHTML('afterend', ic(RINGS[n], 'b1-rg'));
    }
  }
  var pending = false;
  function schedule(){
    if(pending) return;
    pending = true;
    requestAnimationFrame(function(){ pending = false; decorate(); });
  }
  function start(){
    decorate();
    new MutationObserver(schedule).observe(document.body, {childList: true, subtree: true});
  }
  if(document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
