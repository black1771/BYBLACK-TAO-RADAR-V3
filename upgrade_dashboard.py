from pathlib import Path

p = Path("dashboard.html")
s = p.read_text()

if 'id="minerModal"' in s:
    print("Miner Detail zaten eklenmiş.")
    raise SystemExit(0)

css = """
.modal{display:none;position:fixed;inset:0;z-index:99;background:#030812df;padding:18px;align-items:center;justify-content:center}
.modal.show{display:flex}
.modalbox{width:min(680px,100%);max-height:88vh;overflow:auto;background:#101a29;border:1px solid #31516f;border-radius:15px;padding:20px;box-shadow:0 20px 80px #000}
.modalhead{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px}
.modalhead h2{margin:0}.closebtn{font-size:20px;padding:5px 12px}
.detailgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px}
.detail{background:#0a1320;border:1px solid #203149;border-radius:9px;padding:12px;min-width:0}
.detail small{display:block;color:var(--muted);font-size:10px;letter-spacing:1px;margin-bottom:6px}
.detail strong{font-size:13px;overflow-wrap:anywhere}
.detail.wide{grid-column:1/-1}
.detailstatus{display:flex;justify-content:space-between;gap:10px;padding:10px 0;border-bottom:1px solid #203149}
.minerrow{cursor:pointer}
.minerrow:hover td{background:#1b3048}
@media(max-width:520px){.detailgrid{grid-template-columns:1fr}.detail.wide{grid-column:auto}.modal{padding:9px}.modalbox{padding:14px}}
"""

if "</style>" not in s:
    raise SystemExit("CSS bölümü bulunamadı.")
s = s.replace("</style>", css + "\n</style>", 1)

modal = """
<div class="modal" id="minerModal" role="dialog" aria-modal="true" aria-label="Miner detayları">
 <div class="modalbox">
  <div class="modalhead">
   <div><h2 id="modalTitle">MINER DETAIL</h2><div class="muted" id="modalSubtitle">Miner bilgileri</div></div>
   <button class="closebtn" id="closeModal" aria-label="Kapat">✕</button>
  </div>
  <div id="modalBody" class="muted">Miner verisi yükleniyor...</div>
 </div>
</div>
"""

footer = '<div class="footer">'
if footer not in s:
    raise SystemExit("Footer bölümü bulunamadı.")
s = s.replace(footer, modal + "\n" + footer, 1)

start = s.find("function renderMiners(){")
end = s.find("async function load(){", start)
if start < 0 or end < 0:
    raise SystemExit("renderMiners fonksiyonu bulunamadı; dosya değiştirilmedi.")

new_func = r'''function renderMiners(){
 const n=$("netuid").value,sort=$("sort").value;
 let rows=minerData.filter(m=>!n||String(m.netuid)===n);
 rows.sort((a,b)=>sort==="fast"?(Number(a.benchmark?.median_ms??Infinity)-Number(b.benchmark?.median_ms??Infinity)):(Number(b.incentive||0)-Number(a.incentive||0)));
 $("minerRows").innerHTML=rows.map(m=>`<tr class="minerrow" data-netuid="${m.netuid}" data-uid="${m.uid}" title="Miner detayını aç"><td>SN${m.netuid}</td><td>${m.uid}</td><td>${m.endpoint||"—"}</td><td>${m.benchmark?.median_ms==null?"—":num(m.benchmark.median_ms)+" ms"}</td><td>${num(m.incentive,6)}</td><td>${m.endpoint_verified?"✓ Zincirle eşleşiyor":"—"}</td></tr>`).join("")||'<tr><td colspan="6">Miner bulunamadı</td></tr>';
}
function esc(v){
 return String(v??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
}
function detailCard(label,value,wide=false){
 return `<div class="detail ${wide?"wide":""}"><small>${esc(label)}</small><strong>${esc(value)}</strong></div>`;
}
async function openMiner(netuid,uid){
 const modal=$("minerModal"),body=$("modalBody");
 $("modalTitle").textContent=`SN${netuid} · UID ${uid}`;
 $("modalSubtitle").textContent="Miner detayları API üzerinden alınıyor";
 body.textContent="Veri yükleniyor...";
 modal.classList.add("show");
 try{
  const m=await get(`/api/miners/${encodeURIComponent(netuid)}/${encodeURIComponent(uid)}`);
  const b=m.benchmark||{},tcp=m.tcp||{};
  body.innerHTML=`
   <div class="detailgrid">
    ${detailCard("NETUID","SN"+m.netuid)}
    ${detailCard("MINER UID",m.uid)}
    ${detailCard("HOTKEY",m.hotkey,true)}
    ${detailCard("ENDPOINT",m.endpoint,true)}
    ${detailCard("TCP DURUMU",tcp.status||"Bilinmiyor")}
    ${detailCard("SON TCP ÖLÇÜMÜ",tcp.latency_ms==null?"—":num(tcp.latency_ms)+" ms")}
    ${detailCard("BENCHMARK MEDYAN",b.median_ms==null?"Ölçülmedi":num(b.median_ms)+" ms")}
    ${detailCard("BENCHMARK MİN / MAKS",b.min_ms==null?"—":num(b.min_ms)+" / "+num(b.max_ms)+" ms")}
    ${detailCard("BAŞARILI DENEME",`${b.success??0} / ${b.attempts??0}`)}
    ${detailCard("INCENTIVE",num(m.incentive,8))}
    ${detailCard("DIVIDENDS",num(m.dividends,8))}
   </div>
   <div style="margin-top:16px">
    <div class="detailstatus"><span>Endpoint zincir kaydıyla eşleşiyor</span><b class="${m.endpoint_verified?"green":""}">${m.endpoint_verified?"EVET":"DOĞRULANMADI"}</b></div>
    <div class="detailstatus"><span>Protokol testi</span><b>${m.protocol_tested?"TEST EDİLDİ":"TEST EDİLMEDİ"}</b></div>
    <div class="detailstatus"><span>AI kalite testi</span><b>${m.ai_quality_tested?"TEST EDİLDİ":"TEST EDİLMEDİ"}</b></div>
   </div>
   <div class="warning">TCP ölçümü ağ bağlantısını gösterir; miner'ın AI yanıt süresini veya model kalitesini kanıtlamaz.</div>`;
 }catch(e){body.textContent="Miner detayı alınamadı: "+e.message;}
}
function closeMiner(){ $("minerModal").classList.remove("show"); }
'''

s = s[:start] + new_func + s[end:]

anchor = '$("refresh").addEventListener("click",load);'
events = '''
$("minerRows").addEventListener("click",e=>{
 const row=e.target.closest("tr[data-netuid][data-uid]");
 if(row) openMiner(row.dataset.netuid,row.dataset.uid);
});
$("closeModal").addEventListener("click",closeMiner);
$("minerModal").addEventListener("click",e=>{if(e.target===$("minerModal"))closeMiner();});
document.addEventListener("keydown",e=>{if(e.key==="Escape")closeMiner();});
'''
if anchor not in s:
    raise SystemExit("Event bağlantı noktası bulunamadı.")
s = s.replace(anchor, anchor + "\n" + events, 1)

p.write_text(s)
print("Dashboard güncellendi: Miner Detail modalı eklendi.")
