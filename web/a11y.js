/* VYRA accessibility layer. Standalone: reads the page, never touches the RAG adapter or API. */
(function(){
'use strict';
const KEY='vyra_a11y',D=document.documentElement;
/* How the name VYRA is spoken, inside the same voice as the rest. Change these words to change the sound. Text on screen stays VYRA. */
const SPOKEN_NAME_AR='فَايْرَا',SPOKEN_NAME_EN='vyra';
const def={net:false,fs:0,hc:false,rm:matchMedia('(prefers-reduced-motion: reduce)').matches,alerts:false,simple:false,voice:false,auto:false,rate:1,phr:[]};
let st=Object.assign({},def,JSON.parse(localStorage.getItem(KEY)||'{}'));
const save=()=>localStorage.setItem(KEY,JSON.stringify(st));
const lang=()=>D.lang==='en'?'en':'ar';
const T={
ar:{btn:'إتاحة',title:'الإتاحة',sub:'خيارات تخلي VYRA مناسبة للجميع، منهم الصم وضعاف السمع والمستخدمين غير الناطقين.',close:'إغلاق',
 size:'حجم النص',hc:'تباين عالٍ',hcd:'ألوان وحدود أوضح',rm:'تقليل الحركة',rmd:'يوقف الحركة والانتقالات',
 al:'تنبيهات مرئية وتسمية الأحداث',ald:'أي حدث في التطبيق يظهر كوميض على الشاشة وشريط مكتوب',
 sim:'عرض مبسّط للإجابات',simd:'الإجابة في خطوات قصيرة مع أيقونات',
 board:'لوحة العبارات',boardd:'اضغط على عبارة لإرسالها أو عرضها بحجم كبير أو نطقها بصوت عالٍ',openb:'فتح لوحة العبارات',
 inp:'الإدخال',inpd:'الإدخال كتابة أو ضغط. الميكروفون لا يشتغل إلا لو شغّلتِ وضع الصوت.',
 sl:'لغة الإشارة',sld:'ترجمة لغة الإشارة الحقيقية (حروف أو كلمات) تحتاج نموذجًا مدرّبًا على بيانات لغة الإشارة العربية. غير متوفرة حاليًا.',soon:'قريبًا',
 reset:'إعادة الضبط',a_ok:'وصلت إجابة جديدة',a_err:'حدث خطأ',how:'أُنشئت الخطوات تلقائيًا من نص الإجابة بقواعد بسيطة، النص الأصلي تحته.',
 steps:'الخطوات',orig:'النص الأصلي',send:'إرسال',show:'عرض كبير',speak:'نطق',add:'أضيفي عبارة',addph:'اكتبي عبارتك',save:'حفظ',del:'حذف',
 sp_na:'النطق غير متاح في هذا المتصفح',sent:'أُرسلت العبارة',cats:{h:'مساعدة',o:'الطلبات',c:'التواصل'},
 ph:{h:[['أحتاج مساعدة من فضلك'],['لا أستطيع الكلام، اكتب لي من فضلك'],['أنا لا أسمع، لا تتصل بي هاتفيًا']],
 o:[['أريد إلغاء طلبي'],['أريد إرجاع منتج'],['أين طلبي الآن؟'],['كيف أغيّر عنوان التوصيل؟']],
 c:[['اكتب ببطء من فضلك'],['هل يمكنك تبسيط الشرح؟'],['شكرًا لك'],['نعم'],['لا']]},shown:'للعرض'},
en:{btn:'Accessibility',title:'Accessibility',sub:'Options that make VYRA work for everyone, including deaf and hard-of-hearing users and people who do not speak.',close:'Close',
 size:'Text size',hc:'High contrast',hcd:'Clearer colors and borders',rm:'Reduce motion',rmd:'Stops animation and transitions',
 al:'Visual alerts and event captions',ald:'Every app event shows as a screen flash and a written caption',
 sim:'Simple answer view',simd:'Answers in short steps with icons',
 board:'Phrase board',boardd:'Tap a phrase to send it, show it large, or speak it aloud',openb:'Open phrase board',
 inp:'Input',inpd:'Input is typed or tapped. The microphone is used only if you turn on voice mode.',
 sl:'Sign language',sld:'Real sign-language translation (letters or words) needs a model trained on sign-language data. Not available yet.',soon:'Planned',
 reset:'Reset',a_ok:'A new answer arrived',a_err:'Something went wrong',how:'Steps are built automatically from the answer text with simple rules. The original text is below.',
 steps:'Steps',orig:'Original text',send:'Send',show:'Show large',speak:'Speak',add:'Add a phrase',addph:'Type your phrase',save:'Save',del:'Delete',
 sp_na:'Speech is not available in this browser',sent:'Phrase sent',cats:{h:'Help',o:'Orders',c:'Talking'},
 ph:{h:[['I need help, please'],['I cannot speak, please type to me'],['I cannot hear, please do not call me']],
 o:[['I want to cancel my order'],['I want to return a product'],['Where is my order now?'],['How do I change my delivery address?']],
 c:[['Please write slowly'],['Can you explain it more simply?'],['Thank you'],['Yes'],['No']]},shown:'Shown'}};

Object.assign(T.ar,{au:'قراءة الإجابات بصوت عالٍ تلقائيًا',aud:'لمن يسمع ولا يتكلم: اكتبي أو اضغطي على عبارة وتسمعي الإجابة والمصادر بدون ضغط أي زر.',vo:'وضع الصوت',vod:'اسألي بصوتك وتسمعي الإجابة والمصادر بصوت عالٍ. مخصص لمن لا يرى الشاشة.',spd:'سرعة القراءة',slow:'بطيء',norm:'عادي',fast:'سريع',
 mic:'اسأل بصوتك',micoff:'إيقاف الاستماع',listen:'أسمعك الآن، تفضّل بالسؤال',nospeech:'التعرف على الكلام غير متاح في هذا المتصفح. استخدم Chrome أو Edge.',micerr:'تعذّر الاستماع. اسمحي بالميكروفون وتأكدي من الإنترنت.',
 working:'VYRA تبحث في المستندات الآن',readsrc:'المصادر',page:'صفحة',readb:'اقرأ الإجابة',stop:'إيقاف القراءة',heard:'سمعت',
 cap:'حالة الصوت',cap_sr:'التعرف على الكلام',cap_tts:'القراءة بصوت عالٍ',cap_ar:'صوت عربي',yes:'متاح',no:'غير متاح',keys:'اختصارات لوحة المفاتيح',
 k1:'Alt + M: ابدأ أو أوقف الميكروفون',k2:'Alt + S: انتقل لخانة السؤال',k3:'Alt + A: افتح الإتاحة',k4:'Esc: أوقف القراءة وأغلق النوافذ',skip:'انتقل إلى المحادثة',voicenote:'الميكروفون والقراءة يعتمدان على المتصفح. التعرف على الكلام يحتاج إنترنت وChrome أو Edge. لو جهازك مفيهوش صوت عربي، فعّلي خيار الصوت عبر الإنترنت (اختياري).'});
Object.assign(T.ar,{nt:'صوت عربي عبر الإنترنت',ntd:'للأجهزة اللي مفيهاش صوت عربي. يرسل نص الإجابة إلى Google لتحويله لصوت.',nonet:'مفيش صوت عربي في الجهاز. فعّلي "صوت عربي عبر الإنترنت" في الإتاحة.',ttsfail:'تعذر تشغيل الصوت. تأكدي من الإنترنت.'});Object.assign(T.en,{nt:'Arabic voice over the internet',ntd:'For devices without an Arabic voice. Sends the answer text to Google to turn into speech.',nonet:'No Arabic voice on this device. Turn on "Arabic voice over the internet" in Accessibility.',ttsfail:'Could not play audio. Check your internet.',au:'Read answers aloud automatically',aud:'For people who hear but do not speak: type or tap a phrase and hear the answer and its sources, no button needed.',vo:'Voice mode',vod:'Ask with your voice and hear the answer and its sources read aloud. Built for people who cannot see the screen.',spd:'Reading speed',slow:'Slow',norm:'Normal',fast:'Fast',
 mic:'Ask by voice',micoff:'Stop listening',listen:'Listening, go ahead and ask',nospeech:'Speech recognition is not available in this browser. Use Chrome or Edge.',micerr:'Could not listen. Allow the microphone and check your internet.',
 working:'VYRA is searching the documents',readsrc:'Sources',page:'page',readb:'Read answer',stop:'Stop reading',heard:'Heard',
 cap:'Voice status',cap_sr:'Speech recognition',cap_tts:'Read aloud',cap_ar:'Arabic voice',yes:'Available',no:'Not available',keys:'Keyboard shortcuts',
 k1:'Alt + M: start or stop the microphone',k2:'Alt + S: jump to the question box',k3:'Alt + A: open accessibility',k4:'Esc: stop reading and close dialogs',skip:'Skip to the conversation',voicenote:'The microphone and reading depend on the browser. Speech recognition needs internet and Chrome or Edge. Arabic voice depends on the voices installed on your device.'});
const t=k=>T[lang()][k];
const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
const IC={
 a11y:'<circle cx="12" cy="4.5" r="2"/><path d="M5 8.5l7 1.5 7-1.5M12 10v4.5M8.5 21l3.5-6.5 3.5 6.5"/>',
 x:'<path d="M6 6l12 12M18 6L6 18"/>',clock:'<circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/>',
 back:'<path d="M9 7L4 12l5 5"/><path d="M4 12h10a6 6 0 0 1 0 8h-3"/>',card:'<rect x="3" y="6" width="18" height="12" rx="2.5"/><path d="M3 10.5h18M7 15h3"/>',
 truck:'<path d="M3 7h11v9H3zM14 10h4l3 3v3h-7"/><circle cx="7" cy="17.5" r="1.8"/><circle cx="17" cy="17.5" r="1.8"/>',
 box:'<path d="M4 8l8-4 8 4v8l-8 4-8-4z"/><path d="M4 8l8 4 8-4M12 12v8"/>',cancel:'<circle cx="12" cy="12" r="8.5"/><path d="M9 9l6 6M15 9l-6 6"/>',
 check:'<circle cx="12" cy="12" r="8.5"/><path d="M8.5 12.5l2.5 2.5 4.5-5"/>',speak:'<path d="M4 10v4h3.5L12 18V6L7.5 10z"/><path d="M15.5 9a4 4 0 0 1 0 6M18 6.5a8 8 0 0 1 0 11"/>',
 expand:'<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',send:'<path d="M4 12l16-8-6 16-3-7z"/>',bell:'<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 20.5h4"/>',
 hands:'<path d="M8 12V6.5a1.5 1.5 0 0 1 3 0V11M11 11V5a1.5 1.5 0 0 1 3 0v6M14 11V6.5a1.5 1.5 0 0 1 3 0V13a6 6 0 0 1-6 6h-1a5 5 0 0 1-4-2l-2-3a1.5 1.5 0 0 1 2.4-1.8L8 14"/>',
 grid:'<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',trash:'<path d="M5 7h14M9 7V4.5h6V7M7 7l1 13h8l1-13"/>',kbd:'<rect x="3" y="6.5" width="18" height="11" rx="2.5"/><path d="M7 10.5h.01M11 10.5h.01M15 10.5h.01M7.5 14h9"/>'};
Object.assign(IC,{mic:'<rect x="9" y="3.5" width="6" height="11" rx="3"/><path d="M5.5 11.5a6.5 6.5 0 0 0 13 0M12 18v3"/>',ear:'<path d="M8 10a4 4 0 1 1 8 0c0 2.5-3 3-3 6a2.5 2.5 0 0 1-5 0"/>'});
const ic=n=>`<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${IC[n]}</svg>`;
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));

function apply(){
 D.dataset.fs=st.fs;D.toggleAttribute('data-hc',st.hc);D.toggleAttribute('data-rm',st.rm);D.toggleAttribute('data-simple',st.simple);D.toggleAttribute('data-voice',st.voice);
 D.style.setProperty('--z',[1,1.15,1.3][st.fs]);
 decorate();
}
/* ---------- top-bar button ---------- */
function ensureBtn(){
 document.querySelectorAll('#acts,.lacts').forEach(h=>{
  const old=h.querySelector('.a11yb');
  if(old){ if(old.dataset.l===lang())return; old.remove(); }
  const b=document.createElement('button');b.className='tbtn a11yb';b.dataset.l=lang();b.setAttribute('aria-haspopup','dialog');b.title=t('title');
  b.innerHTML=ic('a11y')+'<span class="hideS">'+esc(t('btn'))+'</span>';
  b.onclick=openPanel;h.insertBefore(b,h.firstChild);
 });
}
/* ---------- panel ---------- */
let panel;
function seg(vals,cur,k){return '<div class="seg small a11yseg" role="group">'+vals.map(v=>`<button type="button" data-fs="${v[0]}" class="${cur===v[0]?'on':''}" aria-pressed="${cur===v[0]}" style="font-size:${v[2]}px">${v[1]}</button>`).join('')+'</div>'}
function sw(id,on){return `<button type="button" class="sw${on?' on':''}" id="${id}" role="switch" aria-checked="${on}"></button>`}
function openPanel(){
 closePanel();
 panel=document.createElement('div');panel.className='a11yp';panel.innerHTML=`<div class="a11yscrim"></div><aside role="dialog" aria-modal="true" aria-label="${esc(t('title'))}" tabindex="-1">
 <div class="a11yh"><span class="a11yico">${ic('a11y')}</span><div><h2>${esc(t('title'))}</h2><p>${esc(t('sub'))}</p></div><button class="ibtn a11yx" aria-label="${esc(t('close'))}">${ic('x')}</button></div>
 <div class="a11yb2">
 <div class="a11yr"><div><b>${esc(t('size'))}</b></div>${seg([[0,'A',13],[1,'A',16],[2,'A',20]],st.fs)}</div>
 <div class="a11yr"><div><b>${esc(t('hc'))}</b><small>${esc(t('hcd'))}</small></div>${sw('a_hc',st.hc)}</div>
 <div class="a11yr"><div><b>${esc(t('rm'))}</b><small>${esc(t('rmd'))}</small></div>${sw('a_rm',st.rm)}</div>
<div class="a11yr"><div><b>${esc(t('au'))}</b><small>${esc(t('aud'))}</small></div>${sw('a_au',st.auto)}</div>
<div class="a11yr"><div><b>${esc(t('nt'))}</b><small>${esc(t('ntd'))}</small></div>${sw('a_net',st.net)}</div>
<div class="a11yr"><div><b>${esc(t('vo'))}</b><small>${esc(t('vod'))}</small></div>${sw('a_vo',st.voice)}</div>
 ${st.voice||st.auto?`<div class="a11yr"><div><b>${esc(t('spd'))}</b></div><div class="seg small a11yseg" role="group">${[[0.8,'slow'],[1,'norm'],[1.25,'fast']].map(v=>`<button type="button" data-rate="${v[0]}" class="${st.rate===v[0]?'on':''}" aria-pressed="${st.rate===v[0]}">${esc(t(v[1]))}</button>`).join('')}</div></div>
 <div class="a11yc"><span class="a11yico sm">${ic('ear')}</span><div><b>${esc(t('cap'))}</b><small>${esc(t('cap_sr'))}: ${SR?t('yes'):t('no')}<br>${esc(t('cap_tts'))}: ${('speechSynthesis' in window)?t('yes'):t('no')}<br>${esc(t('cap_ar'))}: ${hasAr()?t('yes'):t('no')}</small><small>${esc(t('voicenote'))}</small></div></div>
 <div class="a11yc"><div><b>${esc(t('keys'))}</b><small>${esc(t('k1'))}<br>${esc(t('k2'))}<br>${esc(t('k3'))}<br>${esc(t('k4'))}</small></div></div>`:''}
  <div class="a11yr"><div><b>${esc(t('al'))}</b><small>${esc(t('ald'))}</small></div>${sw('a_al',st.alerts)}</div>
 <div class="a11yr"><div><b>${esc(t('sim'))}</b><small>${esc(t('simd'))}</small></div>${sw('a_sim',st.simple)}</div>
 <div class="a11yc"><span class="a11yico sm">${ic('grid')}</span><div><b>${esc(t('board'))}</b><small>${esc(t('boardd'))}</small></div><button class="btn pri" id="a_board">${esc(t('openb'))}</button></div>
 <div class="a11yc"><span class="a11yico sm">${ic('kbd')}</span><div><b>${esc(t('inp'))}</b><small>${esc(t('inpd'))}</small></div></div>
 <div class="a11yc soon"><span class="a11yico sm">${ic('hands')}</span><div><b>${esc(t('sl'))}</b><small>${esc(t('sld'))}</small></div><span class="pill">${esc(t('soon'))}</span></div>
 <button class="btn a11yreset" id="a_reset">${esc(t('reset'))}</button></div></aside>`;
 document.body.appendChild(panel);
 const a=panel.querySelector('aside');a.focus();
 panel.querySelector('.a11yscrim').onclick=closePanel;panel.querySelector('.a11yx').onclick=closePanel;
 panel.querySelectorAll('[data-fs]').forEach(b=>b.onclick=()=>{st.fs=+b.dataset.fs;save();apply();openPanel()});
 const tg=(id,k)=>panel.querySelector('#'+id).onclick=()=>{st[k]=!st[k];save();apply();openPanel()};
 tg('a_hc','hc');tg('a_vo','voice');tg('a_au','auto');tg('a_net','net');panel.querySelectorAll('[data-rate]').forEach(b=>b.onclick=()=>{st.rate=+b.dataset.rate;save();openPanel()});tg('a_rm','rm');tg('a_al','alerts');tg('a_sim','simple');
 panel.querySelector('#a_board').onclick=()=>{closePanel();openBoard()};
 panel.querySelector('#a_reset').onclick=()=>{st=Object.assign({},def,{phr:st.phr});save();apply();openPanel()};
}
function closePanel(){if(panel){panel.remove();panel=null}}
/* ---------- phrase board ---------- */
let board;
function speakText(s){
  say(s);
}
function sendPhrase(s){
 closeBoard();
 try{if(typeof go==='function')go('chat')}catch(e){}
 setTimeout(()=>{const ta=document.querySelector('#ta'),sd=document.querySelector('#sd');if(!ta||!sd)return;ta.value=s;ta.dispatchEvent(new Event('input'));sd.disabled=false;sd.click();},120);
}
function bigShow(s){
 const o=document.createElement('div');o.className='a11ybig';o.setAttribute('role','dialog');o.setAttribute('aria-label',t('shown'));o.tabIndex=-1;
 o.innerHTML=`<button class="ibtn a11yx" aria-label="${esc(t('close'))}">${ic('x')}</button><div class="txt" dir="${lang()==='en'?'ltr':'rtl'}">${esc(s)}</div>`;
 o.onclick=()=>o.remove();document.body.appendChild(o);o.focus();
}
function openBoard(){
 closeBoard();
 const L=lang(),cats=Object.keys(T[L].ph);
 const mine=st.phr.map((p,i)=>[p,i]);
 const card=(txt,i)=>`<div class="phc"><div class="pht">${esc(txt)}</div><div class="pha"><button data-send="${esc(txt)}" title="${esc(t('send'))}" aria-label="${esc(t('send'))}">${ic('send')}</button><button data-show="${esc(txt)}" title="${esc(t('show'))}" aria-label="${esc(t('show'))}">${ic('expand')}</button><button data-say="${esc(txt)}" title="${esc(t('speak'))}" aria-label="${esc(t('speak'))}">${ic('speak')}</button>${i!=null?`<button data-del="${i}" title="${esc(t('del'))}" aria-label="${esc(t('del'))}">${ic('trash')}</button>`:''}</div></div>`;
 board=document.createElement('div');board.className='a11yp board';
 board.innerHTML=`<div class="a11yscrim"></div><section role="dialog" aria-modal="true" aria-label="${esc(t('board'))}" tabindex="-1"><div class="a11yh"><span class="a11yico">${ic('grid')}</span><div><h2>${esc(t('board'))}</h2><p>${esc(t('boardd'))}</p></div><button class="ibtn a11yx" aria-label="${esc(t('close'))}">${ic('x')}</button></div>
 <div class="a11yb2">${cats.map(c=>`<div class="phcat">${esc(t('cats')[c])}</div><div class="phg">${T[L].ph[c].map(p=>card(p[0])).join('')}</div>`).join('')}
 ${mine.length?`<div class="phcat">${esc(t('add').split(' ')[0]==='Add'?'Mine':'عباراتي')}</div><div class="phg">${mine.map(m=>card(m[0],m[1])).join('')}</div>`:''}
 <form class="phadd"><input class="inp" id="phin" maxlength="120" placeholder="${esc(t('addph'))}" aria-label="${esc(t('add'))}"><button class="btn pri" type="submit">${ic('plus')}${esc(t('save'))}</button></form></div></section>`;
 document.body.appendChild(board);board.querySelector('section').focus();
 board.querySelector('.a11yscrim').onclick=closeBoard;board.querySelector('.a11yx').onclick=closeBoard;
 board.querySelectorAll('[data-send]').forEach(b=>b.onclick=()=>sendPhrase(b.dataset.send));
 board.querySelectorAll('[data-show]').forEach(b=>b.onclick=()=>bigShow(b.dataset.show));
 board.querySelectorAll('[data-say]').forEach(b=>b.onclick=()=>speakText(b.dataset.say));
 board.querySelectorAll('[data-del]').forEach(b=>b.onclick=()=>{st.phr.splice(+b.dataset.del,1);save();openBoard()});
 board.querySelector('form').onsubmit=e=>{e.preventDefault();const v=board.querySelector('#phin').value.trim();if(v){st.phr.push(v);save();openBoard()}};
}
function closeBoard(){if(board){board.remove();board=null}}
document.addEventListener('keydown',e=>{if(e.key==='Escape'){const big=document.querySelector('.a11ybig');if(big){big.remove();return}if(board)closeBoard();else closePanel()}});
/* ---------- visual alerts + captions ---------- */
let capT;
function flash(msg,icon){
 let c=document.getElementById('a11ycap');
 if(!c){c=document.createElement('div');c.id='a11ycap';c.className='a11ycap';c.setAttribute('role','status');c.setAttribute('aria-live','polite');document.body.appendChild(c)}
 c.innerHTML=`${ic(icon||'bell')}<span>${esc(msg)}</span>`;c.classList.add('on');
 if(!st.rm){D.classList.remove('a11yflash');void D.offsetWidth;D.classList.add('a11yflash')}
 clearTimeout(capT);capT=setTimeout(()=>c.classList.remove('on'),4200);
}
/* ---------- simple view ---------- */
const KW=[[/إلغاء|الغاء|cancel/i,'cancel'],[/إرجاع|ارجاع|استرجاع|المبلغ|refund|return|back/i,'back'],[/دفع|بطاقة|بطاقه|pay|card/i,'card'],[/شحن|توصيل|ship|deliver/i,'truck'],[/يوم|ساعة|ساعات|خلال|days?|hours?|within|minutes/i,'clock'],[/منتج|عبوة|طلب|package|product|item|order/i,'box']];
function icoFor(s){for(const k of KW)if(k[0].test(s))return k[1];return 'check'}
function steps(txt){
 return txt.replace(/\s+/g,' ').split(/(?<=[.!؟?۔])\s+/).map(s=>s.replace(/[.!]+$/,'').trim()).filter(s=>s.length>2).slice(0,6);
}
function decorate(){
 document.querySelectorAll('.msg.ai').forEach(m=>{
  const txt=m.querySelector('.txt');if(!txt||m.querySelector('.pipe'))return;
  const ex=m.querySelector('.a11ysimple');
  if(!st.simple){if(ex)ex.remove();return}
  if(ex&&ex.dataset.l===lang())return;if(ex)ex.remove();
  const raw=[...txt.childNodes].map(n=>n.classList&&n.classList.contains('cite')?'':n.textContent).join('');
  const ss=steps(raw);if(!ss.length)return;
  const d=document.createElement('div');d.className='a11ysimple';d.dataset.l=lang();
  d.innerHTML=`<div class="sh">${esc(t('steps'))}</div><ol>${ss.map((s,i)=>`<li><span class="n">${i+1}</span><span class="sic">${ic(icoFor(s))}</span><span class="stx">${esc(s)}</span></li>`).join('')}</ol><div class="sn">${esc(t('how'))}</div>`;
  txt.parentNode.insertBefore(d,txt);txt.classList.add('a11yorig');
 });
}

/* ---------- voice mode ---------- */
let voices=[];const loadV=()=>{try{voices=speechSynthesis.getVoices()}catch(e){}};if('speechSynthesis' in window){loadV();speechSynthesis.onvoiceschanged=loadV}
function hasAr(){return voices.some(v=>/^ar/i.test(v.lang))}
let netA=null,netId=0;
function netStop(){netId++;if(netA){try{netA.pause()}catch(e){}netA=null}}
function pieces(text,L){
 const t0=String(text).replace(/VYRA/gi,L==='en'?SPOKEN_NAME_EN:SPOKEN_NAME_AR).replace(/\s+/g,' ').trim();
 const sents=t0.split(/(?<=[.!؟?،:])\s+/).filter(Boolean),out=[];let cur='';
 sents.forEach((x,i)=>{while(x.length>170){let k=x.lastIndexOf(' ',170);if(k<40)k=170;if(cur){out.push(cur);cur=''}out.push(x.slice(0,k));x=x.slice(k).trim()}
  if(i===0){out.push(x);return}
  if((cur+' '+x).trim().length>170){if(cur)out.push(cur);cur=x}else cur=(cur+' '+x).trim()});
 if(cur)out.push(cur);return out.map(p=>[p,L]);
}
function netMk(pc){const a=new Audio('https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl='+pc[1]+'&q='+encodeURIComponent(pc[0]));a.preload='auto';return a}
function netSay(text,L,after,fail){
 netStop();const id=netId,parts=pieces(text,L);let i=0,nxt=null;
 const bad=()=>{if(id===netId){netStop();fail&&fail()}};
 const next=()=>{if(id!==netId)return;if(i>=parts.length){after&&after();return}
  const a=nxt||netMk(parts[i]);i++;nxt=i<parts.length?netMk(parts[i]):null;
  a.playbackRate=st.rate;netA=a;a.onended=next;a.onerror=bad;a.play().catch(bad)};
 next();
}
function say(text,after){
 const L0=lang()==='en'?'en':'ar';
 if(L0==='ar'&&!hasAr()&&!st.net&&!window.__nn){window.__nn=1;flash(t('nonet'),'bell')}
 if(L0==='ar'&&!hasAr()&&st.net&&navigator.onLine!==false){if('speechSynthesis' in window)speechSynthesis.cancel();netSay(text,'ar',after,()=>flash(t('ttsfail'),'bell'));return}
 if(!('speechSynthesis' in window))return;speechSynthesis.cancel();netStop();
 const L=lang()==='en'?'en':'ar';const parts=pieces(text,L);let i=0;
 const next=()=>{if(i>=parts.length){after&&after();return}const pc=parts[i++];const u=new SpeechSynthesisUtterance(pc[0]);const tl=pc[1]==='en'?'en-US':'ar-EG';u.lang=tl;u.rate=st.rate;const v=voices.find(v=>v.lang.toLowerCase().startsWith(tl.toLowerCase()))||voices.find(v=>v.lang.toLowerCase().startsWith(pc[1]));if(v)u.voice=v;u.onend=next;u.onerror=next;speechSynthesis.speak(u)};next();
}
function beep(f){try{const a=new (window.AudioContext||window.webkitAudioContext)(),o=a.createOscillator(),g=a.createGain();o.frequency.value=f;g.gain.value=.08;o.connect(g);g.connect(a.destination);o.start();setTimeout(()=>{o.stop();a.close()},120)}catch(e){}}
function live(msg){let l=document.getElementById('a11ylive');if(!l){l=document.createElement('div');l.id='a11ylive';l.className='a11ysr';l.setAttribute('aria-live','polite');l.setAttribute('role','status');document.body.appendChild(l)}l.textContent='';setTimeout(()=>{l.textContent=msg},30)}
let rec=null,listening=false;
function micToggle(){
 if(listening&&rec){rec.stop();return}
 if(!SR){flash(t('nospeech'),'bell');live(t('nospeech'));return}
 speechSynthesis&&speechSynthesis.cancel();
 const ta=document.querySelector('#ta');if(!ta)return;
 rec=new SR();rec.lang=lang()==='en'?'en-US':'ar-EG';rec.interimResults=true;rec.continuous=false;rec.maxAlternatives=1;let fin='';
 rec.onstart=()=>{listening=true;beep(660);syncMic();live(t('listen'));flash(t('listen'),'mic')};
 rec.onresult=e=>{let tx='';for(const r of e.results){tx+=r[0].transcript;if(r.isFinal)fin=tx}ta.value=tx;ta.dispatchEvent(new Event('input'))};
 rec.onerror=e=>{if(e.error!=='no-speech'&&e.error!=='aborted'){flash(t('micerr'),'bell');live(t('micerr'))}};
 rec.onend=()=>{listening=false;beep(440);syncMic();const v=(ta.value||'').trim();if(v){live(t('heard')+': '+v);const sd=document.querySelector('#sd');if(sd){sd.disabled=false;sd.click()}}};
 try{rec.start()}catch(e){}
}
function syncMic(){const b=document.getElementById('a11ymic');if(!b)return;b.classList.toggle('rec',listening);b.setAttribute('aria-pressed',listening);b.setAttribute('aria-label',listening?t('micoff'):t('mic'));b.title=b.getAttribute('aria-label')}
function ensureMic(){
 const sd=document.querySelector('#sd');let b=document.getElementById('a11ymic');
 if(!st.voice||!sd){if(b)b.remove();return}
 if(b&&b.dataset.l===lang()&&b.nextElementSibling===sd)return;if(b)b.remove();
 b=document.createElement('button');b.type='button';b.id='a11ymic';b.className='send a11ymic';b.dataset.l=lang();b.innerHTML=ic('mic');b.onclick=micToggle;sd.parentNode.insertBefore(b,sd);syncMic();
}
function answerSpeech(m){
 const txt=m.querySelector('.a11yorig,.txt');if(!txt)return '';
 const tx=[...txt.childNodes].map(n=>n.classList&&n.classList.contains('cite')?'':n.textContent).join('').trim();
 const src=[...m.querySelectorAll('.src')].map(s=>{const n=s.querySelector('.nm'),p=s.querySelector('.pg');return (n?n.textContent:'')+(p&&p.textContent?' '+p.textContent:'')}).filter(Boolean);
 return tx+(src.length?' . '+t('readsrc')+': '+src.join('، '):'');
}
function addReadBtn(){
 document.querySelectorAll('.msg.ai').forEach(m=>{
  if(m.querySelector('.pipe')||!(st.voice||st.auto)){const x=m.querySelector('.a11yread');if(x&&!(st.voice||st.auto))x.remove();return}
  const acts=m.querySelector('.acts');if(!acts||acts.querySelector('.a11yread'))return;
  const b=document.createElement('button');b.type='button';b.className='ibtn a11yread';b.innerHTML=ic('speak')+esc(t('readb'));b.onclick=()=>say(answerSpeech(m));acts.insertBefore(b,acts.firstChild);
 });
}
function a11yMarkup(){
 const cb=document.querySelector('#cb');if(cb&&!cb.getAttribute('role')){cb.setAttribute('role','log');cb.setAttribute('aria-live','polite');cb.setAttribute('aria-relevant','additions');cb.setAttribute('aria-label',lang()==='en'?'Conversation':'المحادثة');cb.id==='cb'&&cb.setAttribute('tabindex','0')}
 const nv=document.querySelector('.nav');if(nv&&!nv.getAttribute('aria-label'))nv.setAttribute('aria-label',lang()==='en'?'Main navigation':'التنقل الرئيسي');
 document.querySelectorAll('.nav button').forEach(b=>{if(b.classList.contains('on'))b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')});
 document.querySelectorAll('button:not([aria-label])').forEach(b=>{if(!b.textContent.trim()&&b.title)b.setAttribute('aria-label',b.title)});
 const ta=document.querySelector('#ta');if(ta&&!ta.getAttribute('aria-label'))ta.setAttribute('aria-label',ta.placeholder||'');
 const mn=document.querySelector('.main');if(mn&&!mn.getAttribute('role'))mn.setAttribute('role','main');
 if(!document.getElementById('a11yskip')&&document.querySelector('#cb,.main')){const a=document.createElement('a');a.id='a11yskip';a.className='a11yskip';a.href='#';a.textContent=t('skip');a.onclick=e=>{e.preventDefault();const c=document.querySelector('#ta')||document.querySelector('.main');c&&c.focus()};document.body.insertBefore(a,document.body.firstChild)}
 const sk=document.getElementById('a11yskip');if(sk&&sk.textContent!==t('skip'))sk.textContent=t('skip');
}
document.addEventListener('keydown',e=>{
 if(e.altKey&&!e.ctrlKey&&!e.metaKey){const k=(e.code||'').replace('Key','');
  if(k==='M'){e.preventDefault();if(!st.voice){st.voice=true;save();apply()}tick();micToggle()}
  else if(k==='S'){e.preventDefault();const ta=document.querySelector('#ta');ta&&ta.focus()}
  else if(k==='A'){e.preventDefault();openPanel()}}
 if(e.key==='Escape'){netStop();if('speechSynthesis' in window)speechSynthesis.cancel()}
});
/* ---------- observer ---------- */
let lastAns=-1,raf=0;
function tick(){
 raf=0;ensureBtn();ensureMic();a11yMarkup();
 const ms=[...document.querySelectorAll('.msg.ai')].filter(m=>!m.querySelector('.pipe'));
 if(lastAns<0)lastAns=ms.length;
 else if(ms.length>lastAns){lastAns=ms.length;if(st.voice||st.auto){const mm=ms[ms.length-1];setTimeout(()=>{const sp=answerSpeech(mm);live(sp);say(sp)},400)}if(st.alerts)flash(ms[ms.length-1].querySelector('.err')?t('a_err'):t('a_ok'),'check')}
 else if(ms.length<lastAns)lastAns=ms.length;
 decorate();addReadBtn();
 if(st.voice&&document.querySelector('.pipe')&&!document.body.dataset.wk){document.body.dataset.wk=1;live(t('working'))}if(!document.querySelector('.pipe'))delete document.body.dataset.wk;
}
new MutationObserver(()=>{if(!raf)raf=requestAnimationFrame(tick)}).observe(document.body,{childList:true,subtree:true});
apply();tick();
window.VyraA11y={open:openPanel,board:openBoard,say:say,state:()=>st};
})();
