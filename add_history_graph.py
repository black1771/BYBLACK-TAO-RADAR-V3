from pathlib import Path

p = Path("dashboard.html")
s = p.read_text()

if "loadMinerHistory" in s:
    print("History grafiği zaten eklenmiş.")
    raise SystemExit(0)

helper = r'''
async function loadMinerHistory(netuid, uid){
 const body=$("modalBody");
 const section=document.createElement("div");
 section.className="detail wide";
 section.style.marginTop="16px";
 section.innerHTML=`
  <small>MINER PERFORMANCE HISTORY</small>
  <div id="historyStatus" style="margin:12px 0;color:var(--muted)">Geçmiş ölçümler yükleniyor...</div>
  <div id="historyChart"></div>
  <div id="historyRecords" style="margin-top:12px"></div>`;
 body.appendChild(section);

 try{
  const data=await get(`/api/miners/${netuid}/${uid}/history?limit=100`);
  const rows=data.results||[];
  const status=section.querySelector("#historyStatus");
  const chart=section.querySelector("#historyChart");
  const records=section.querySelector("#historyRecords");

  status.textContent=`Toplam ${data.count} geçmiş ölçüm`;

  if(!rows.length){
   chart.textContent="Henüz geçmiş ölçüm bulunmuyor.";
   return;
  }

  const values=rows.map(x=>Number(x.median_ms)).filter(Number.isFinite);
  const width=600,height=190,pad=35;
  const min=Math.min(...values),max=Math.max(...values);
  const range=Math.max(1,max-min);
  const points=rows.map((r,i)=>{
   const x=pad+(rows.length===1?0:i*(width-2*pad)/(rows.length-1));
   const y=height-pad-((Number(r.median_ms)-min)/range)*(height-2*pad);
   return {x,y,r};
  });

  const polyline=points.map(p=>`${p.x},${p.y}`).join(" ");
  const circles=points.map(p=>
   `<circle cx="${p.x}" cy="${p.y}" r="5" fill="#36d9ff"><title>${esc(num(p.r.median_ms))} ms</title></circle>`
  ).join("");

  chart.innerHTML=`
   <div style="overflow-x:auto">
    <svg viewBox="0 0 ${width} ${height}" width="100%" role="img" aria-label="TCP medyan geçmiş grafiği">
     <line x1="${pad}" y1="${height-pad}" x2="${width-pad}" y2="${height-pad}" stroke="#52657d"/>
     <line x1="${pad}" y1="${pad}" x2="${pad}" y2="${height-pad}" stroke="#52657d"/>
     <polyline points="${polyline}" fill="none" stroke="#36d9ff" stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>
     ${circles}
     <text x="${pad}" y="18" fill="#91a3b9" font-size="12">${esc(num(max))} ms</text>
     <text x="${pad}" y="${height-5}" fill="#91a3b9" font-size="12">${esc(num(min))} ms</text>
    </svg>
   </div>
   <div style="font-size:11px;color:var(--muted)">Yalnızca TCP bağlantı medyanı · düşük değer daha kısa bağlantı süresi demektir.</div>`;

  records.innerHTML=rows.slice().reverse().map(r=>`
   <div class="detailstatus">
    <span>${esc(r.measured_at?new Date(r.measured_at).toLocaleString("tr-TR"):"Tarih yok")}</span>
    <b class="cyan">${esc(num(r.median_ms))} ms</b>
   </div>`).join("");
 }catch(e){
  section.querySelector("#historyStatus").textContent="Geçmiş yüklenemedi: "+e.message;
 }
}
'''

anchor = "function closeMiner(){"
if anchor not in s:
    raise SystemExit("closeMiner noktası bulunamadı. Dosya değiştirilmedi.")

s = s.replace(anchor, helper + "\n" + anchor, 1)

catch_anchor = ' }catch(e){body.textContent="Miner detayı alınamadı: "+e.message;}'
if catch_anchor not in s:
    raise SystemExit("Miner detay fonksiyonu bulunamadı. Dosya değiştirilmedi.")

s = s.replace(
    catch_anchor,
    '  await loadMinerHistory(netuid,uid);\n' + catch_anchor,
    1
)

p.write_text(s)
print("Miner History grafiği eklendi.")
