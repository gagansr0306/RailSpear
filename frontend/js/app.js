// LocoAnalytics frontend: talks to the Flask API, draws charts, route map and PDF report
(function(){
  var $=function(id){return document.getElementById(id)};
  var last=null, current=null, trips=[];
  var C={red:'var(--red)',amber:'var(--amber)',blue:'var(--blue)',grey:'var(--muted)'};

  function fmt(s){s=Math.round(s);var m=Math.floor(s/60),r=s%60;return m+':'+(r<10?'0':'')+r}

  function colorFor(t){return t==='Overspeed'?C.red:t==='Harsh acceleration'?C.amber:t==='Harsh braking'?C.blue:C.grey}

  function draw(d,r,cfg){
    var W=900,H=300,L=46,R=14,T=14,B=34,mv=Math.max(cfg.lim*1.15,r.max*1.1),dur=r.dur||1;
    var x=function(t){return L+(t/dur)*(W-L-R)}, y=function(v){return T+(1-v/mv)*(H-T-B)};
    var s='',g;
    for(g=0;g<=4;g++){var v=mv*g/4;s+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(v)+'" y2="'+y(v)+'" stroke="var(--edge)" stroke-width="1"/><text x="'+(L-8)+'" y="'+(y(v)+4)+'" text-anchor="end" font-size="11" fill="var(--muted)">'+Math.round(v)+'</text>';}
    for(g=0;g<=5;g++){var t=dur*g/5;s+='<text x="'+x(t)+'" y="'+(H-10)+'" text-anchor="middle" font-size="11" fill="var(--muted)">'+fmt(t)+'</text>';}
    s+='<line x1="'+L+'" x2="'+(W-R)+'" y1="'+y(cfg.lim)+'" y2="'+y(cfg.lim)+'" stroke="var(--red)" stroke-dasharray="6 5" stroke-width="1.4"/><text x="'+(W-R)+'" y="'+(y(cfg.lim)-6)+'" text-anchor="end" font-size="11" fill="var(--red)">Limit '+cfg.lim+' km/h</text>';
    var pts=d.map(function(p){return x(p.t).toFixed(1)+','+y(p.v).toFixed(1)}).join(' ');
    s+='<polygon points="'+x(0)+','+y(0)+' '+pts+' '+x(dur)+','+y(0)+'" fill="var(--blue)" opacity=".12"/>';
    s+='<polyline points="'+pts+'" fill="none" stroke="var(--blue)" stroke-width="2.2" stroke-linejoin="round"/>';
    r.ev.forEach(function(e){
      var mid=(e.t+e.end)/2,best=d.reduce(function(a,p){return Math.abs(p.t-mid)<Math.abs(a.t-mid)?p:a});
      s+='<circle cx="'+x(best.t)+'" cy="'+y(best.v)+'" r="6" fill="'+colorFor(e.type)+'" stroke="var(--bg1)" stroke-width="2"><title>'+e.type+' at '+fmt(e.t)+'</title></circle>';
    });
    $('chart').innerHTML=s;
  }

  function esc(s){return String(s).replace(/[&<>"']/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]})}

  function band(s){return s>=85?'var(--green)':s>=65?'var(--amber)':'var(--red)'}

  function verdictOf(s){return s>=85?'Smooth and compliant':s>=65?'Needs attention':'Review required'}

  function drawMap(d,r,cfg){
    var pts=d.filter(function(p){return p.lat!==undefined}),svg=$('map'),note=$('mapnote');
    if(pts.length<2){svg.innerHTML='';svg.style.display='none';note.textContent='Add latitude and longitude columns to your CSV to see the route map. The sample trip includes a route.';return;}
    svg.style.display='';
    var W=900,H=320,pad=36,k=Math.cos(pts[0].lat*Math.PI/180);
    var X=pts.map(function(p){return p.lon*k}),Y=pts.map(function(p){return -p.lat});
    var x0=Math.min.apply(null,X),x1=Math.max.apply(null,X),y0=Math.min.apply(null,Y),y1=Math.max.apply(null,Y);
    var sc=Math.min((W-2*pad)/((x1-x0)||1),(H-2*pad)/((y1-y0)||1));
    var ox=(W-(x1-x0)*sc)/2,oy=(H-(y1-y0)*sc)/2;
    var px=function(i){return (ox+(X[i]-x0)*sc).toFixed(1)},py=function(i){return (oy+(Y[i]-y0)*sc).toFixed(1)};
    var s='',i;
    for(i=1;i<pts.length;i++){
      var col=pts[i].v>cfg.lim?'var(--red)':pts[i].v<1?'var(--muted)':'var(--blue)';
      s+='<line x1="'+px(i-1)+'" y1="'+py(i-1)+'" x2="'+px(i)+'" y2="'+py(i)+'" stroke="'+col+'" stroke-width="4" stroke-linecap="round"/>';
    }
    r.ev.forEach(function(e){
      var mid=(e.t+e.end)/2,bi=0,bd=1e18;
      pts.forEach(function(p,ix){var dd=Math.abs(p.t-mid);if(dd<bd){bd=dd;bi=ix;}});
      s+='<circle cx="'+px(bi)+'" cy="'+py(bi)+'" r="7" fill="'+colorFor(e.type)+'" stroke="var(--bg1)" stroke-width="2"><title>'+e.type+' at '+fmt(e.t)+'</title></circle>';
    });
    var e1=pts.length-1;
    s+='<circle cx="'+px(0)+'" cy="'+py(0)+'" r="6" fill="var(--green)" stroke="var(--bg1)" stroke-width="2"/><text x="'+(+px(0)+10)+'" y="'+(+py(0)-10)+'" font-size="12" font-weight="700" fill="var(--text)">Start</text>';
    s+='<circle cx="'+px(e1)+'" cy="'+py(e1)+'" r="6" fill="var(--text)" stroke="var(--bg1)" stroke-width="2"/><text x="'+(+px(e1)-10)+'" y="'+(+py(e1)+20)+'" text-anchor="end" font-size="12" font-weight="700" fill="var(--text)">End</text>';
    svg.innerHTML=s;
    note.textContent='Route drawn from the GPS points in the file. Red sections are above the speed limit; dots mark detected events.';
  }

  function makePDF(){
    if(!last)return;
    if(!window.jspdf){$('msg').textContent='The PDF tool did not load. Check your connection and try again.';return;}
    var r=last.r,d=last.d,cfg=last.cfg,M=40,W=595,y=52,i;
    var doc=new window.jspdf.jsPDF({unit:'pt',format:'a4'});
    var rgb={'Overspeed':[220,60,90],'Harsh acceleration':[230,150,20],'Harsh braking':[30,130,190],'Prolonged idle':[120,120,120]};
    doc.setFont('helvetica','bold');doc.setFontSize(22);doc.text('LocoAnalytics trip report',M,y);
    y+=20;doc.setFont('helvetica','normal');doc.setFontSize(10);doc.setTextColor(100);
    doc.text('Source: '+last.src+'   |   Generated: '+new Date().toLocaleDateString(),M,y);doc.setTextColor(0);
    y+=46;doc.setFont('helvetica','bold');doc.setFontSize(44);doc.text(String(r.score),M,y);
    doc.setFontSize(13);doc.text(verdictOf(r.score),M+100,y-22);
    doc.setFont('helvetica','normal');doc.setFontSize(10);doc.setTextColor(100);doc.text('Trip score out of 100',M+100,y-6);doc.setTextColor(0);
    y+=30;doc.setFontSize(11);
    var st=[['Maximum speed',r.max.toFixed(0)+' km/h'],['Average speed',r.avg.toFixed(0)+' km/h'],['Distance',r.dist.toFixed(1)+' km'],['Duration',fmt(r.dur)+' min'],['Idle time',fmt(r.idle)+' min'],['Events found',String(r.ev.length)]];
    st.forEach(function(s,ix){var cx=M+(ix%3)*175,cy=y+Math.floor(ix/3)*34;doc.setTextColor(100);doc.setFontSize(9);doc.text(s[0],cx,cy);doc.setTextColor(0);doc.setFontSize(13);doc.setFont('helvetica','bold');doc.text(s[1],cx,cy+15);doc.setFont('helvetica','normal');});
    y+=84;
    doc.setFont('helvetica','bold');doc.setFontSize(12);doc.text('Speed profile',M,y);y+=10;
    var cw=W-2*M,ch=150,mv=Math.max(cfg.lim*1.15,r.max*1.1),dur=r.dur||1;
    var gx=function(t){return M+(t/dur)*cw},gy=function(v){return y+ch-(v/mv)*ch};
    doc.setDrawColor(200);doc.setLineWidth(.5);doc.rect(M,y,cw,ch);
    doc.setDrawColor(220,60,90);doc.setLineDashPattern([4,3],0);doc.line(M,gy(cfg.lim),M+cw,gy(cfg.lim));doc.setLineDashPattern([],0);
    doc.setFontSize(8);doc.setTextColor(220,60,90);doc.text('Limit '+cfg.lim+' km/h',M+cw-4,gy(cfg.lim)-3,{align:'right'});doc.setTextColor(0);
    doc.setDrawColor(30,130,190);doc.setLineWidth(1.3);
    var step=Math.max(1,Math.ceil(d.length/300));
    for(i=step;i<d.length;i+=step){doc.line(gx(d[i-step].t),gy(d[i-step].v),gx(d[i].t),gy(d[i].v));}
    r.ev.forEach(function(e){var mid=(e.t+e.end)/2,b=d.reduce(function(a,p){return Math.abs(p.t-mid)<Math.abs(a.t-mid)?p:a});var c=rgb[e.type];doc.setFillColor(c[0],c[1],c[2]);doc.circle(gx(b.t),gy(b.v),3.2,'F');});
    y+=ch+14;doc.setFontSize(8);doc.setTextColor(100);doc.text('Time in minutes: 0 to '+fmt(dur)+'. Dots mark detected events (red overspeed, amber acceleration, blue braking, grey idle).',M,y);doc.setTextColor(0);
    y+=28;doc.setFont('helvetica','bold');doc.setFontSize(12);doc.text('Detected events',M,y);y+=16;doc.setFontSize(10);
    if(!r.ev.length){doc.setFont('helvetica','normal');doc.text('No events detected with the current settings.',M,y);y+=16;}
    r.ev.forEach(function(e){
      if(y>790){doc.addPage();y=52;}
      var c=rgb[e.type];doc.setFillColor(c[0],c[1],c[2]);doc.circle(M+4,y-3,3,'F');
      doc.setFont('helvetica','bold');doc.text(e.type,M+14,y);doc.setFont('helvetica','normal');doc.text(fmt(e.t),M+150,y);
      var ln=doc.splitTextToSize(e.detail||'',W-2*M-200);doc.text(ln,M+200,y);y+=Math.max(16,ln.length*12+4);
    });
    y+=16;if(y>740){doc.addPage();y=52;}
    doc.setFont('helvetica','bold');doc.setFontSize(12);doc.text('Recommendations',M,y);y+=16;doc.setFont('helvetica','normal');doc.setFontSize(10);
    last.rec.forEach(function(t){var ln=doc.splitTextToSize('- '+t,W-2*M);if(y+ln.length*13>800){doc.addPage();y=52;}doc.text(ln,M,y);y+=ln.length*13+6;});
    doc.setFontSize(8);doc.setTextColor(120);doc.text('LocoAnalytics analyses recorded data only. It does not control the locomotive, brakes or traction.',M,820);
    doc.save('locoanalytics-report.pdf');
  }


  var API='';
  function detectApi(){
    return fetch('/api/health').then(function(r){return r.json()}).then(function(j){if(j.status!=='ok')throw 0;})
      .catch(function(){API='http://127.0.0.1:5000';});
  }
  function api(path,opts){
    return fetch(API+path,opts).then(function(res){
      if(res.status===204)return null;
      return res.text().then(function(txt){
        var j=null; try{j=JSON.parse(txt);}catch(e){}
        if(j===null)throw new Error('The server did not return JSON (HTTP '+res.status+'). Run "python run.py" and open http://127.0.0.1:5000 in the browser instead of Live Server or a file.');
        if(!res.ok)throw new Error(j.error||'Request failed ('+res.status+')');
        return j;
      });
    });
  }
  function fail(e){ $('msg').textContent=e.message==='Failed to fetch'?'Cannot reach the server. Start it with: python run.py':e.message; }
  function settings(){return {speed_limit:+$('c-lim').value||100,harsh_accel:+$('c-acc').value||1,harsh_brake:+$('c-brk').value||1,idle_seconds:+$('c-idle').value||120};}
  function json(body){return {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)};}

  function show(t){
    current=t;
    var m=t.metrics;
    var r={ev:t.events,max:m.max,avg:m.avg,dist:m.dist,idle:m.idle,dur:m.dur,score:t.score};
    var d=t.series.map(function(p){var o={t:p.t,v:p.v};if(p.lat!=null&&p.lon!=null){o.lat=p.lat;o.lon=p.lon;}return o;});
    var cfg={lim:t.config.speed_limit};
    $('results').className='on';
    $('score').textContent=t.score;
    var arc=$('arc'); arc.style.transition='stroke-dashoffset .9s ease';
    arc.setAttribute('stroke',band(t.score));
    requestAnimationFrame(function(){arc.setAttribute('stroke-dashoffset',465*(1-t.score/100))});
    $('verdict').textContent=t.verdict;
    $('source').textContent=t.name+' · '+t.points+' readings';
    var st=[['Maximum speed',m.max.toFixed(0),'km/h'],['Average speed',m.avg.toFixed(0),'km/h'],['Distance',m.dist.toFixed(1),'km'],['Duration',fmt(m.dur),'min'],['Idle time',fmt(m.idle),'min'],['Events found',t.events.length,'']];
    $('stats').innerHTML=st.map(function(a){return '<div class="glass stat"><span>'+a[0]+'</span><b>'+a[1]+'</b><em>'+a[2]+'</em></div>'}).join('');
    draw(d,r,cfg);
    $('rows').innerHTML=t.events.length?t.events.map(function(e){return '<tr><td><span class="tag" style="color:'+colorFor(e.type)+'">'+esc(e.type)+'</span></td><td>'+fmt(e.t)+'</td><td>'+esc(e.detail)+'</td></tr>'}).join(''):'<tr><td colspan="3">No events detected with the current settings.</td></tr>';
    $('recs').innerHTML=t.recommendations.map(function(x){return '<li>'+esc(x)+'</li>'}).join('');
    last={d:d,r:r,cfg:cfg,src:t.name,rec:t.recommendations};
    drawMap(d,r,cfg);
    $('c-lim').value=t.config.speed_limit; $('c-acc').value=t.config.harsh_accel; $('c-brk').value=t.config.harsh_brake; $('c-idle').value=t.config.idle_seconds;
    renderDash();
  }

  function refresh(){ return api('/api/trips').then(function(list){trips=list;renderDash();}); }
  function renderDash(){
    var box=$('dash');
    if(!trips.length){box.style.display='none';return;}
    box.style.display='';
    var avg=trips.reduce(function(s,x){return s+x.score},0)/trips.length;
    var ev=trips.reduce(function(s,x){return s+x.n_overspeed+x.n_brake+x.n_accel+x.n_idle},0);
    $('dashsum').textContent=trips.length+(trips.length>1?' trips':' trip')+' saved · average score '+avg.toFixed(0)+' · '+ev+' events in total'+(trips.length<2?'. Add more trips to compare them.':'');
    $('bars').innerHTML=trips.map(function(x){return '<div class="bar"><span class="sub">'+esc(x.name)+'</span><div><i style="width:'+x.score+'%;background:'+band(x.score)+'"></i></div><b>'+x.score+'</b></div>'}).join('');
    $('dashrows').innerHTML=trips.map(function(x){return '<tr><td>'+esc(x.name)+'</td><td><b style="color:'+band(x.score)+'">'+x.score+'</b></td><td>'+x.max_speed.toFixed(0)+'</td><td>'+x.avg_speed.toFixed(0)+'</td><td>'+x.distance.toFixed(1)+'</td><td>'+x.n_overspeed+'</td><td>'+x.n_brake+'</td><td>'+x.n_accel+'</td><td>'+x.n_idle+'</td><td style="white-space:nowrap"><button class="btn ghost" data-open="'+x.id+'" style="padding:5px 10px">Open</button> <button class="btn ghost" data-del="'+x.id+'" style="padding:5px 10px">Delete</button></td></tr>'}).join('');
  }

  function create(request){ $('msg').textContent=''; return request.then(function(t){return refresh().then(function(){show(t);});}).catch(fail); }
  function uploadAll(files){
    var chain=Promise.resolve();
    Array.prototype.forEach.call(files,function(f){
      chain=chain.then(function(){
        var fd=new FormData(); fd.append('file',f); fd.append('config',JSON.stringify(settings()));
        return create(api('/api/trips',{method:'POST',body:fd}));
      });
    });
  }
  function addSample(v){ return create(api('/api/samples/'+v,json(settings()))); }

  $('file').addEventListener('change',function(e){ uploadAll(e.target.files); e.target.value=''; });
  $('sample').addEventListener('click',function(){ addSample('standard'); });
  $('demo').addEventListener('click',function(){ addSample('smooth').then(function(){return addSample('risky')}).then(function(){return addSample('standard')}); });
  $('rerun').addEventListener('click',function(){
    if(!current){$('msg').textContent='Upload a CSV or load the sample trip first.';return;}
    create(api('/api/trips/'+current.id+'/rerun',json(settings())));
  });
  $('pdf').addEventListener('click',makePDF);
  $('csvx').addEventListener('click',function(){ if(current)window.location=API+'/api/trips/'+current.id+'/events.csv'; });
  $('clear').addEventListener('click',function(){
    api('/api/trips',{method:'DELETE'}).then(function(){trips=[];current=null;$('results').className='';}).catch(fail);
  });
  $('dashrows').addEventListener('click',function(e){
    var o=e.target.getAttribute('data-open'),x=e.target.getAttribute('data-del');
    if(o)api('/api/trips/'+o).then(show).catch(fail);
    if(x)api('/api/trips/'+x,{method:'DELETE'}).then(function(){
      return refresh().then(function(){
        if(current&&String(current.id)===x){current=null;trips.length?api('/api/trips/'+trips[trips.length-1].id).then(show):$('results').className='';}
      });
    }).catch(fail);
  });
  var drop=$('drop');
  ['dragenter','dragover'].forEach(function(n){drop.addEventListener(n,function(e){e.preventDefault();drop.classList.add('over')})});
  ['dragleave','drop'].forEach(function(n){drop.addEventListener(n,function(e){e.preventDefault();drop.classList.remove('over')})});
  drop.addEventListener('drop',function(e){ uploadAll(e.dataTransfer.files); });

  detectApi().then(refresh).then(function(){ if(trips.length)return api('/api/trips/'+trips[trips.length-1].id).then(show); }).catch(fail);
})();