/* Сцена на странице входа: провода под током, окна города мигают, 3D-иконки (three.js), карточки по клику.
   Перенесено из старой страницы входа без изменений поведения. */
(function(){
  var $ = function(s,r){return (r||document).querySelector(s)};
  var $$ = function(s,r){return Array.prototype.slice.call((r||document).querySelectorAll(s))};
/* ── сцена: наведи — подсветка, нажми — карточка с подробностями ── */
  var DATA={
    hub:{t:'Единая сеть связи',s:'Одна сеть соединяет дома, офисы, жилые комплексы, серверные и заводы.',
         b:['Единый центр управления сетью','Кабели и радиоканалы в одной системе','Понятный личный кабинет абонента']},
    wifi:{t:'Wi-Fi дома',s:'Быстрый интернет для квартиры и частного дома.',
         b:['Оптоволокно до самого порога','Wi-Fi без «мёртвых зон» по всему дому','Тариф меняется в личном кабинете']},
    shield:{t:'Безопасность и шифрование',s:'Защищённые каналы связи для офисов и бизнеса.',
         b:['Шифрование трафика между офисами','Защита от сетевых атак','Контроль доступа сотрудников']},
    monitor:{t:'Цифровое ТВ и видео',s:'Телевидение и видео для жилых комплексов.',
         b:['Телевидение в высоком качестве','Видеонаблюдение во дворе и подъездах','Один счёт на все услуги']},
    cloud:{t:'Облако и резервные копии',s:'Данные хранятся в серверной и не пропадают.',
         b:['Автоматические резервные копии','Доступ к файлам с любого устройства','Резервное питание и каналы связи']},
    gear:{t:'Связь для производства',s:'Стабильные каналы для заводов и автоматизации.',
         b:['Выделенные каналы без перебоев','Подключение датчиков и станков','Круглосуточный контроль сети']},
    tower:{t:'Беспроводная связь',s:'Покрытие там, где кабель не дотянуть.',
         b:['Радиоканал для удалённых объектов','Резерв, если кабель повреждён','Быстрое подключение новых точек']}
  };
  var NS='http://www.w3.org/2000/svg';
  var scene=$('.stage'), svg=$('#svg');
  var tip=document.createElement('div'); tip.className='tip'; tip.setAttribute('role','dialog'); scene.appendChild(tip);

  /* 3D-иконки: если WebGL недоступен — сцена просто остаётся без иконок */
  var three=null;
  /* плавающие 3D-иконки над домами убраны (мешали) — three остаётся null */
  function hov(node,mode){ if(three&&node&&node.dataset.i3d)three.setMode(node.dataset.i3d,mode); }

  /* под каждый кабель — светящаяся «подложка», она вспыхивает при наведении */
  var cabG=$$('#cables > g');
  /* заряды: свет плавно рождается у начала кабеля, набирает силу и плавно гаснет у конца.
     Короткие кабели (как у офиса) — один заряд с паузой, чтобы не мелькало. */
  var TAIL=4, SPEED=70, sparks=[];
  cabG.forEach(function(g){
    var cab=g.querySelector('.cab'), d=cab.getAttribute('d'); cab.remove();
    var back=g.dataset.back==='1', DL=parseFloat(g.dataset.dl)||0;
    var h=document.createElementNS(NS,'path'); h.setAttribute('d',d); h.setAttribute('class','hot');
    var l=document.createElementNS(NS,'path'); l.setAttribute('d',d); l.setAttribute('class','live');
    g.appendChild(h); g.appendChild(l);
    var L=l.getTotalLength()||1, STEPS=Math.max(24,Math.ceil(L/3)), tab=[]; for(var q=0;q<=STEPS;q++){var pq=l.getPointAtLength(L*q/STEPS); tab.push([pq.x,pq.y])} var short=L<120, T=Math.max(2.2,Math.min(6.5,L/SPEED)), n=(short||L<300)?1:2;
    var packs=[];
    for(var k=0;k<n;k++){
      var dots=[];
      for(var j=0;j<TAIL;j++){
        var gl=document.createElementNS(NS,'circle'), co=document.createElementNS(NS,'circle');
        gl.setAttribute('fill','url(#gSpark)'); co.setAttribute('fill','#fff');
        g.appendChild(gl); g.appendChild(co); dots.push({gl:gl,co:co,vis:true});
      }
      packs.push(dots);
    }
    sparks.push({tab:tab,STEPS:STEPS,path:l,L:L,T:T,cyc:T+(short?2.4:.5),DL:DL,back:back,packs:packs});
  });
  function ss(x){x=Math.max(0,Math.min(1,x));return x*x*(3-2*x)}
  function env(u){return ss(u/.22)*ss((1-u)/.22)}   /* 0 → 1 → 0 вдоль пути */
  var stageEl=$('.stage');
  var lastT=0;
  function sparkLoop(now){
    requestAnimationFrame(sparkLoop);
    if(now-lastT<32)return; lastT=now;
    if(!stageEl.offsetWidth||document.hidden)return;                   /* сцена скрыта (телефон) — не считаем */
    var s=now/1000;
    sparks.forEach(function(c){
      c.packs.forEach(function(dots,k){
        var u=(((s+c.DL)/c.cyc+k/c.packs.length)%1+1)%1, p=u*c.cyc/c.T;
        dots.forEach(function(d,j){
          var tj=p-j*.035;
          if(tj<=0||tj>=1){ if(d.vis){d.gl.setAttribute('opacity',0);d.co.setAttribute('opacity',0);d.vis=false} return }
          d.vis=true;
          var e=env(tj), f=1-j/TAIL, pq=c.tab[Math.round((c.back?1-tj:tj)*c.STEPS)]||c.tab[0], pt={x:pq[0],y:pq[1]};
          d.gl.setAttribute('cx',pt.x.toFixed(1));d.gl.setAttribute('cy',pt.y.toFixed(1));d.gl.setAttribute('r',(12*e*(.5+.5*f)).toFixed(1));d.gl.setAttribute('opacity',(e*f).toFixed(2));
          d.co.setAttribute('cx',pt.x.toFixed(1));d.co.setAttribute('cy',pt.y.toFixed(1));d.co.setAttribute('r',(3.8*e*(.4+.6*f)).toFixed(1));d.co.setAttribute('opacity',(e*f).toFixed(2));
        });
      });
    });
  }
  if(!(window.matchMedia&&window.matchMedia('(prefers-reduced-motion: reduce)').matches))requestAnimationFrame(sparkLoop);
  function setHot(node,on){
    var c=node.dataset.cable;
    cabG.forEach(function(g,i){g.classList.toggle('cab-hot',on&&(c==='all'||+c===i))});
  }

  var active=null, pinned=false, hideT, enterT, pinT;
  function unpinSoon(){clearTimeout(pinT);if(pinned)pinT=setTimeout(close,2000)}   /* убрал мышку — карточка сама закроется */
  function render(node){
    var d=DATA[node.dataset.id];
    tip.innerHTML='<button class="x" type="button" aria-label="Закрыть">×</button><h3>'+d.t+'</h3><p>'+d.s+'</p>'+
      '<ul>'+d.b.map(function(x){return '<li>'+x+'</li>'}).join('')+'</ul>'+
      '<div class="more">Нажмите, чтобы узнать больше</div><div class="note">Пример текста для концепта</div>';
    tip.classList.toggle('pinned',pinned);
  }
  function place(node){
    var ctm=svg.getScreenCTM(); if(!ctm)return;
    var pt=svg.createSVGPoint(); pt.x=+node.dataset.ax; pt.y=+node.dataset.ay;
    var p=pt.matrixTransform(ctm), r=scene.getBoundingClientRect(), k=ctm.a, rad=(+node.dataset.r||46)*k;
    var w=tip.offsetWidth, h=tip.offsetHeight, px=p.x-r.left, py=p.y-r.top;
    var top=py+rad+10; if(top+h>r.height-12)top=py-rad-10-h; top=Math.max(12,top);
    var left=Math.max(12,Math.min(r.width-w-12,px-w/2));
    tip.style.left=left+'px'; tip.style.top=top+'px';
  }
  function open(node,pin){
    clearTimeout(hideT);
    if(active&&active!==node){active.classList.remove('on');setHot(active,false);hov(active,0)}
    active=node; pinned=pin; node.classList.toggle('on',pin); hov(node,pin?2:1);
    render(node); setHot(node,true); place(node); tip.classList.add('show');
  }
  function close(){
    if(!active)return;
    active.classList.remove('on'); setHot(active,false); hov(active,0);
    active=null; pinned=false; tip.classList.remove('show','pinned');
  }
  function ripple(node){
    var c=document.createElementNS(NS,'circle'), host;
    c.setAttribute('class','ripple'); c.addEventListener('animationend',function(){(host||c).remove()});
    if(node.dataset.id==='hub'){                       /* кольцо расходится по земле вокруг здания */
      host=document.createElementNS(NS,'g'); host.setAttribute('transform','translate(585,735) scale(1,.52)');
      c.setAttribute('r','70'); c.style.setProperty('--s','3.6'); host.appendChild(c); $('#nodes').appendChild(host);
    } else { host=document.createElementNS(NS,'g'); host.setAttribute('transform','translate('+node.dataset.ax+','+node.dataset.ay+') scale(1,.52)'); c.setAttribute('r','50'); c.style.setProperty('--s','2.6'); host.appendChild(c); $('#nodes').appendChild(host); }
  }
  function activate(node){
    ripple(node); if(three&&node.dataset.i3d)three.kick(node.dataset.i3d);
    if(active===node&&pinned)close(); else open(node,true);
  }

  $$('.node').forEach(function(node){
    node.addEventListener('pointerenter',function(e){
      clearTimeout(pinT);
      if(e.pointerType==='touch'||pinned)return;
      clearTimeout(enterT); enterT=setTimeout(function(){open(node,false)},110);
    });
    node.addEventListener('pointerleave',function(e){
      clearTimeout(enterT);
      if(pinned&&active===node&&e.pointerType!=='touch')unpinSoon();
      if(!pinned){clearTimeout(hideT);hideT=setTimeout(close,140)}
    });
    node.addEventListener('click',function(e){e.stopPropagation();activate(node)});
    node.addEventListener('keydown',function(e){
      if(e.key==='Enter'||e.key===' '){e.preventDefault();activate(node)}
    });
    node.addEventListener('focus',function(){if(!pinned)open(node,false)});
    node.addEventListener('blur',function(){if(!pinned){clearTimeout(hideT);hideT=setTimeout(close,140)}});
  });
  tip.addEventListener('pointerenter',function(){clearTimeout(pinT)});
  tip.addEventListener('pointerleave',function(e){if(e.pointerType!=='touch')unpinSoon()});
  tip.addEventListener('click',function(e){e.stopPropagation();if(e.target.closest('.x'))close()});
  scene.addEventListener('click',close);
  document.addEventListener('keydown',function(e){if(e.key==='Escape')close()});
  window.addEventListener('resize',function(){if(active)place(active)});
})();