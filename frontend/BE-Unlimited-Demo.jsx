import { useState, useEffect, useCallback } from "react";

const API = "https://api.anthropic.com/v1/messages";

// ═══════════════════════════════════════════════
//  DEMO DATA — Built-in, no backend needed
// ═══════════════════════════════════════════════

const COMPANIES = [
  { id:"nile",   name:"مجموعة النيل للتوزيع",    sector:"توزيع",     plan:"Enterprise",   color:"#1a6bff", icon:"🚚",
    users:[{u:"admin",p:"demo2026",name:"أحمد المدير",role:"مدير النظام"},{u:"sales",p:"demo2026",name:"خالد أحمد",role:"مندوب مبيعات"},{u:"store",p:"demo2026",name:"محمد المخزن",role:"مسؤول مخازن"}] },
  { id:"nour",   name:"مستشفى النور الطبية",      sector:"مستشفى",    plan:"Professional", color:"#14b8a6", icon:"🏥",
    users:[{u:"doctor",p:"demo2026",name:"د. منى علي",role:"مدير طبي"},{u:"billing",p:"demo2026",name:"حسن الفواتير",role:"محاسب"}] },
  { id:"delta",  name:"شركة الدلتا للمقاولات",    sector:"مقاولات",   plan:"Enterprise",   color:"#ef4444", icon:"🏗️",
    users:[{u:"pm",p:"demo2026",name:"أشرف حسن",role:"مدير مشاريع"},{u:"fin",p:"demo2026",name:"نور المالية",role:"مدير مالي"}] },
  { id:"amal",   name:"مصنع الأمل للصناعات",      sector:"تصنيع",     plan:"Professional", color:"#f59e0b", icon:"🏭",
    users:[{u:"plant",p:"demo2026",name:"نور الدين فارس",role:"مشرف إنتاج"},{u:"qc",p:"demo2026",name:"هنا الجودة",role:"مراقب جودة"}] },
];

const rand = (mn,mx) => Math.round(Math.random()*(mx-mn)+mn);
const randF = (mn,mx) => parseFloat((Math.random()*(mx-mn)+mn).toFixed(2));

function genInvoices(cid, count=60) {
  const statuses = ["paid","paid","paid","issued","issued","overdue","draft"];
  return Array.from({length:count},(_,i)=>{
    const d = new Date(); d.setDate(d.getDate()-rand(0,180));
    const sub = rand(5000,90000);
    const tax = Math.round(sub*0.14);
    const total = sub+tax;
    const st = statuses[rand(0,statuses.length-1)];
    return {
      id:`${cid}-INV-${String(i+1).padStart(5,"0")}`,
      invoice_number:`INV-2026-${String(i+1).padStart(5,"0")}`,
      issue_date: d.toISOString().slice(0,10),
      customer: ["شركة النيل التجارية","مؤسسة الشرق","سوبر ماركت الأمل","شركة الخليج","مجموعة السويس"][rand(0,4)],
      subtotal: sub, tax_amount: tax, total,
      paid_amount: st==="paid"?total:st==="issued"?Math.round(total*randF(0,0.5)):0,
      status: st,
    };
  }).sort((a,b)=>b.issue_date.localeCompare(a.issue_date));
}

function genProducts(sector) {
  const sets = {
    "توزيع":    [["زيت نباتي ٥ لتر","SKU-001",1240,200,"ok",85,120],["سكر أبيض ٢ كجم","SKU-002",88,150,"warn",42,65],["أرز بسمتي ٥ كجم","SKU-003",12,100,"err",110,160],["شاي أسود","SKU-004",560,80,"ok",28,45],["معجون طماطم","SKU-005",340,60,"ok",18,28],["مكرونة ٥٠٠جم","SKU-006",0,50,"err",12,20],["زيت ذرة ١ لتر","SKU-007",920,120,"ok",52,75]],
    "مستشفى":  [["كمامة N95","MED-001",0,80,"err",120,180],["قفازات لاتكس","MED-002",480,60,"ok",45,75],["كحول ٧٠٪","MED-003",340,50,"ok",35,55],["سرنجة ٥مل","MED-004",2400,500,"ok",8,15],["شاش طبي","MED-005",22,30,"warn",25,40]],
    "مقاولات": [["حديد تسليح ٨مم","CON-001",48,20,"ok",4500,5200],["أسمنت كيس","CON-002",320,50,"ok",85,110],["طوب أحمر","CON-003",15,10,"warn",1200,1500],["دهان أبيض","CON-004",0,10,"err",380,520],["بلاط سيراميك","CON-005",80,20,"ok",120,180]],
    "تصنيع":   [["بولي إيثيلين خام","RAW-001",2400,500,"ok",12000,14000],["صبغ أزرق","RAW-002",80,100,"warn",8500,9500],["عبوة ١ لتر","FIN-001",8400,1000,"ok",0.8,1.5],["عبوة ٥ لتر","FIN-002",3200,500,"ok",2.5,4.2],["عبوة خاصة","FIN-003",0,50,"err",5,8]],
  };
  return (sets[sector]||sets["توزيع"]).map(([name,sku,qty,reorder,status,cost,sale])=>({
    sku,name,qty,reorder_level:reorder,status,cost_price:cost,sale_price:sale,
    stock_value:qty*cost, category:sector==="مستشفى"?"طبي":sector==="تصنيع"?"مواد خام":"غذائي",
  }));
}

function genEmployees(sector) {
  const lists = {
    "توزيع":   [["أحمد محمد سالم","IT","مدير النظام",12000,2000,1500],["منى حسن","الحسابات","محاسب أول",9500,1000,1000],["خالد عبد الله","المبيعات","مدير مبيعات",11000,1500,1500],["سارة إبراهيم","HR","مسؤول توظيف",8000,800,800],["محمد علي","الأسطول","سائق أول",6500,500,800,"leave"],["نور الدين","المستودعات","مسؤول مخازن",7500,700,800]],
    "مستشفى": [["د. منى علي","الإدارة","مدير طبي",18000,3000,2000],["د. أحمد حسن","الطوارئ","طبيب",16000,2500,2000],["سارة محمد","التمريض","رئيس تمريض",9000,1000,1000],["حسن الفواتير","الحسابات","محاسب",8000,800,800],["ليلى يوسف","الصيدلية","صيدلانية",10000,1200,1000]],
    "مقاولات":[["أشرف حسن","الإدارة","مدير عام",20000,3000,2000],["م. كريم عمر","الهندسة","مهندس مشاريع",14000,2000,1500],["نور المالية","الحسابات","مدير مالي",12000,1500,1500],["طارق الموقع","التنفيذ","مشرف موقع",9000,1000,1000],["وليد المشتريات","المشتريات","مسؤول مشتريات",8500,800,800]],
    "تصنيع":  [["نور الدين فارس","الإنتاج","مشرف إنتاج",9000,1000,1000],["عمر الإنتاج","الإنتاج","مشغل خط",6500,500,600],["هنا الجودة","الجودة","مسؤول جودة",8000,800,800],["سامي الصيانة","الصيانة","فني صيانة",7000,600,700],["منى الحسابات","الحسابات","محاسبة",8500,800,800]],
  };
  return (lists[sector]||lists["توزيع"]).map(([name,dept,pos,base,housing,transport,status="active"],i)=>({
    emp_code:`EMP-${String(i+1).padStart(3,"0")}`,
    full_name:name,department:dept,position:pos,
    base_salary:base,housing_allowance:housing,transport_allowance:transport,
    total_package:base+housing+transport,
    status,
    hire_date:`${rand(2016,2023)}-${String(rand(1,12)).padStart(2,"0")}-01`,
  }));
}

function genFleet(sector) {
  if(!["توزيع","مقاولات"].includes(sector)) return [];
  return [
    {code:"TRK-01",plate:"أ ب ج ١٢٣٤",type:"شاحنة كبيرة",  driver:"محمد علي",   area:"القاهرة",     status:"active",      fuel:85,deliveries:18,km:480,lat:30.0622,lng:31.2357},
    {code:"TRK-02",plate:"د هـ و ٥٦٧٨",type:"فان توزيع",    driver:"أشرف سعيد", area:"الجيزة",      status:"active",      fuel:62,deliveries:12,km:310,lat:30.0111,lng:31.1890},
    {code:"TRK-03",plate:"ز ح ط ٩١٠١",type:"فان توزيع",    driver:"كريم مصطفى",area:"الإسكندرية", status:"maintenance", fuel:40,deliveries:9, km:220,lat:31.2001,lng:29.9187},
    {code:"TRK-04",plate:"ي ك ل ١١٢٢",type:"شاحنة صغيرة",  driver:"سامي رأفت", area:"المنصورة",   status:"active",      fuel:78,deliveries:15,km:390,lat:31.0409,lng:31.3785},
    {code:"TRK-05",plate:"م ن س ٣٣٤٤",type:"موتوسيكل",      driver:"عمر فاروق", area:"شبرا",        status:"active",      fuel:95,deliveries:22,km:180,lat:30.0800,lng:31.2450},
    {code:"TRK-06",plate:"ع غ ف ٥٥٦٦",type:"فان توزيع",    driver:"—",          area:"—",           status:"idle",        fuel:20,deliveries:0, km:0,  lat:null,   lng:null},
  ];
}

function buildCompanyData(company) {
  const invoices = genInvoices(company.id);
  const products = genProducts(company.sector);
  const employees = genEmployees(company.sector);
  const fleet = genFleet(company.sector);
  const rev = invoices.reduce((s,i)=>s+i.total,0);
  const collected = invoices.reduce((s,i)=>s+i.paid_amount,0);
  const emp_active = employees.filter(e=>e.status==="active");
  const total_salaries = emp_active.reduce((s,e)=>s+e.total_package,0);
  const stock_value = products.reduce((s,p)=>s+p.stock_value,0);

  const months=["أكتوبر","نوفمبر","ديسمبر","يناير","فبراير","مارس","أبريل","مايو"];
  const base = rand(400000,700000);
  const chart = months.map((m,i)=>({
    month:m,
    sales:Math.round(base*(1+i*0.03)*randF(0.9,1.1)),
    purchases:Math.round(base*(1+i*0.03)*randF(0.55,0.7)),
  }));

  return { company, invoices, products, employees, fleet, chart,
    kpis:{
      revenue_month: Math.round(rev/6),
      revenue_ytd: rev,
      invoices_today: rand(8,45),
      outstanding: Math.round(rev-collected),
      overdue: Math.round((rev-collected)*0.3),
      cash: rand(80000,250000),
      bank: rand(300000,900000),
      employees_active: emp_active.length,
      employees_total: employees.length,
      stock_value: Math.round(stock_value),
      fleet_active: fleet.filter(v=>v.status==="active").length,
      fleet_total: fleet.length,
      growth_mom: randF(-3,22),
      total_salaries,
    },
    alerts:[
      {sev:"critical",icon:"🔴",title:"مخزون حرج",msg:`${products.filter(p=>p.status==="err").length} أصناف نفدت — إعادة طلب فورية`,time:"منذ ٢٢ د"},
      {sev:"high",   icon:"🟡",title:"فاتورة متأخرة",msg:`${invoices.filter(i=>i.status==="overdue").length} فاتورة متأخرة بإجمالي ${Math.round((rev-collected)*0.3).toLocaleString()} جنيه`,time:"منذ ١ س"},
      {sev:"medium", icon:"🟣",title:"موعد ض.ق.م",msg:"الإقرار الشهري — التسليم: ١٥ مايو",time:"منذ ٣ س"},
      {sev:"info",   icon:"🤖",title:"توقع AI",msg:`نمو متوقع ${randF(10,22).toFixed(1)}٪ الشهر القادم`,time:"منذ ٥ د"},
    ],
  };
}

// ═══════════════════════════════════════════════
//  STYLES
// ═══════════════════════════════════════════════
const CSS = `
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@300;400;600;700;900&display=swap');
*{margin:0;padding:0;box-sizing:border-box;-webkit-tap-highlight-color:transparent}
:root{--p:#1a6bff;--pg:#38a3ff;--acc:#ff8c00;--dark:#060e1c;--d2:#0b1728;--d3:#0f1f35;
  --card:rgba(11,23,40,.92);--border:rgba(26,107,255,.18);--text:#ddeeff;--muted:#607a9a;
  --ok:#00c896;--warn:#ffaa00;--err:#ff3d5a;--purple:#a855f7}
html,body,#root{height:100%;font-family:'Cairo',sans-serif;direction:rtl;background:var(--dark);color:var(--text);overflow:hidden}
body::before{content:'';position:fixed;inset:0;pointer-events:none;z-index:0;
  background:radial-gradient(ellipse 70% 50% at 15% 15%,rgba(26,107,255,.1) 0%,transparent 60%),
  radial-gradient(ellipse 50% 40% at 85% 85%,rgba(255,140,0,.07) 0%,transparent 55%)}
body::after{content:'';position:fixed;inset:0;pointer-events:none;z-index:0;
  background-image:linear-gradient(rgba(26,107,255,.03) 1px,transparent 1px),
  linear-gradient(90deg,rgba(26,107,255,.03) 1px,transparent 1px);background-size:44px 44px}
::-webkit-scrollbar{width:4px;height:4px}
::-webkit-scrollbar-thumb{background:rgba(26,107,255,.4);border-radius:2px}
@keyframes fadeUp{from{opacity:0;transform:translateY(14px)}to{opacity:1;transform:translateY(0)}}
@keyframes spin{to{transform:rotate(360deg)}}
@keyframes pulse{0%,100%{opacity:1;transform:scale(1)}50%{opacity:.5;transform:scale(1.3)}}
@keyframes logoGlow{0%,100%{filter:drop-shadow(0 0 10px rgba(56,163,255,.5))}50%{filter:drop-shadow(0 0 22px rgba(56,163,255,.9))}}
.fadeUp{animation:fadeUp .4s ease forwards}
@media(max-width:768px){.hide-mob{display:none!important}}
`;

// ═══════════════════════════════════════════════
//  ATOMS
// ═══════════════════════════════════════════════
function Card({children,style={},delay=0}){
  return <div className="fadeUp" style={{background:"var(--card)",border:"1px solid var(--border)",
    borderRadius:14,padding:16,animationDelay:`${delay}s`,opacity:0,position:"relative",
    overflow:"hidden",...style}}>{children}</div>;
}
function Btn({children,onClick,variant="primary",size="md",style={}}){
  const base={primary:{background:"var(--p)",color:"#fff",border:"none"},
    secondary:{background:"rgba(255,255,255,.06)",color:"var(--text)",border:"1px solid var(--border)"},
    danger:{background:"rgba(255,61,90,.15)",color:"var(--err)",border:"1px solid rgba(255,61,90,.3)"},
    success:{background:"rgba(0,200,150,.15)",color:"var(--ok)",border:"1px solid rgba(0,200,150,.3)"}};
  const sz=size==="sm"?{padding:"4px 10px",fontSize:11}:{padding:"8px 16px",fontSize:12};
  return <button onClick={onClick} style={{...base[variant],...sz,borderRadius:8,cursor:"pointer",
    fontFamily:"Cairo,sans-serif",fontWeight:600,transition:"all .2s",display:"inline-flex",
    alignItems:"center",gap:5,...style}}>{children}</button>;
}
function Badge({status}){
  const m={paid:["#00c896","مدفوعة"],issued:["#38a3ff","صادرة"],overdue:["#ff3d5a","متأخرة"],
    draft:["#6a8fb5","مسودة"],active:["#38a3ff","نشط"],leave:["#a855f7","إجازة"],
    maintenance:["#ffaa00","صيانة"],idle:["#6a8fb5","متوقف"],ok:["#00c896","طبيعي"],
    warn:["#ffaa00","تحذير"],err:["#ff3d5a","حرج"]};
  const [color,label]=m[status]||["#6a8fb5",status];
  return <span style={{padding:"2px 9px",borderRadius:20,fontSize:10,fontWeight:700,
    background:`${color}22`,color,border:`1px solid ${color}44`,whiteSpace:"nowrap"}}>{label}</span>;
}
function Search({value,onChange,placeholder="بحث..."}){
  return <div style={{display:"flex",alignItems:"center",gap:8,background:"rgba(255,255,255,.04)",
    border:"1px solid var(--border)",borderRadius:9,padding:"7px 12px",flex:1,maxWidth:240}}>
    <span style={{color:"var(--muted)",fontSize:13}}>🔍</span>
    <input value={value} onChange={onChange} placeholder={placeholder}
      style={{background:"none",border:"none",outline:"none",color:"var(--text)",
        fontSize:12,fontFamily:"Cairo,sans-serif",width:"100%",direction:"rtl"}}/>
  </div>;
}
function Table({cols,rows}){
  return <div style={{overflowX:"auto"}}>
    <table style={{width:"100%",borderCollapse:"collapse",fontSize:12,minWidth:480}}>
      <thead><tr style={{borderBottom:"1px solid var(--border)"}}>
        {cols.map(c=><th key={c.key} style={{padding:"7px 10px",color:"var(--muted)",fontWeight:600,
          textAlign:"right",fontSize:11,whiteSpace:"nowrap"}}>{c.label}</th>)}
      </tr></thead>
      <tbody>{rows.map((row,i)=>(
        <tr key={i} style={{borderBottom:"1px solid rgba(255,255,255,.04)",transition:"background .15s"}}
          onMouseEnter={e=>e.currentTarget.style.background="rgba(26,107,255,.06)"}
          onMouseLeave={e=>e.currentTarget.style.background="transparent"}>
          {cols.map(c=><td key={c.key} style={{padding:"9px 10px",whiteSpace:"nowrap"}}>
            {c.render?c.render(row[c.key],row):row[c.key]}
          </td>)}
        </tr>
      ))}</tbody>
    </table>
  </div>;
}
function ProgressBar({pct,color="#38a3ff",h=4}){
  return <div style={{height:h,background:"rgba(255,255,255,.07)",borderRadius:h/2,overflow:"hidden"}}>
    <div style={{height:"100%",width:`${Math.min(pct,100)}%`,background:color,borderRadius:h/2,
      boxShadow:`0 0 6px ${color}88`,transition:"width 1.2s ease"}}/>
  </div>;
}

// ═══════════════════════════════════════════════
//  SCREEN 1 — COMPANY SELECT
// ═══════════════════════════════════════════════
function CompanySelect({onSelect}){
  const [search,setSearch]=useState("");
  const filtered=COMPANIES.filter(c=>c.name.includes(search)||c.sector.includes(search));
  return <div style={{position:"fixed",inset:0,display:"flex",flexDirection:"column",
    alignItems:"center",justifyContent:"center",zIndex:10,padding:20,overflowY:"auto"}}>
    <div style={{position:"relative",zIndex:1,width:"100%",maxWidth:700,animation:"fadeUp .5s ease"}}>
      <div style={{textAlign:"center",marginBottom:32}}>
        <div style={{fontSize:56,marginBottom:12}}>🏢</div>
        <h1 style={{fontSize:26,fontWeight:900,marginBottom:6,
          background:"linear-gradient(135deg,#fff,var(--pg) 50%,var(--acc))",
          WebkitBackgroundClip:"text",WebkitTextFillColor:"transparent"}}>
          BE Unlimited ERP — Demo
        </h1>
        <p style={{fontSize:13,color:"var(--muted)"}}>اختر الشركة لتجربة النظام · كلمة المرور للجميع: <strong style={{color:"var(--pg)"}}>demo2026</strong></p>
      </div>
      <div style={{display:"flex",justifyContent:"center",marginBottom:20}}>
        <Search value={search} onChange={e=>setSearch(e.target.value)} placeholder="ابحث باسم الشركة أو القطاع..."/>
      </div>
      <div style={{display:"grid",gridTemplateColumns:"repeat(auto-fill,minmax(300px,1fr))",gap:12}}>
        {filtered.map((c,i)=>(
          <Card key={c.id} delay={i*0.07} style={{cursor:"pointer",transition:"all .25s"}}
            onClick={()=>onSelect(c)}>
            <div style={{position:"absolute",top:0,right:0,width:"100%",height:2,background:c.color}}/>
            <div style={{display:"flex",alignItems:"center",gap:12}}>
              <div style={{width:52,height:52,borderRadius:13,background:`${c.color}18`,
                border:`1px solid ${c.color}33`,display:"flex",alignItems:"center",
                justifyContent:"center",fontSize:26,flexShrink:0}}>{c.icon}</div>
              <div style={{flex:1}}>
                <div style={{fontSize:14,fontWeight:800,marginBottom:3}}>{c.name}</div>
                <div style={{fontSize:11,color:"var(--muted)",marginBottom:6}}>{c.sector}</div>
                <div style={{display:"flex",gap:6}}>
                  <span style={{fontSize:10,padding:"2px 8px",borderRadius:20,
                    background:`${c.color}18`,color:c.color,border:`1px solid ${c.color}33`,fontWeight:700}}>{c.plan}</span>
                  <span style={{fontSize:10,color:"var(--muted)"}}>·</span>
                  <span style={{fontSize:10,color:"var(--muted)"}}>{c.users.length} مستخدمين</span>
                </div>
              </div>
              <span style={{color:"var(--muted)",fontSize:18}}>←</span>
            </div>
          </Card>
        ))}
      </div>
    </div>
  </div>;
}

// ═══════════════════════════════════════════════
//  SCREEN 2 — LOGIN
// ═══════════════════════════════════════════════
function Login({company,onLogin,onBack}){
  const [user,setUser]=useState("");
  const [pass,setPass]=useState("");
  const [err,setErr]=useState("");
  const [loading,setLoading]=useState(false);
  const [showPass,setShowPass]=useState(false);
  const [focused,setFocused]=useState("");

  const login=()=>{
    if(!user||!pass){setErr("أدخل اسم المستخدم وكلمة المرور");return;}
    setErr("");setLoading(true);
    setTimeout(()=>{
      const u=company.users.find(u=>u.u===user&&u.p===pass);
      if(u){onLogin(u);}
      else{setLoading(false);setErr("بيانات خاطئة — كلمة السر: demo2026");}
    },1200);
  };

  return <div style={{position:"fixed",inset:0,display:"flex",alignItems:"center",
    justifyContent:"center",zIndex:10,padding:16}}>
    <div style={{position:"relative",zIndex:1,width:"100%",maxWidth:420,
      background:"rgba(8,18,34,.97)",border:"1px solid rgba(26,107,255,.25)",
      borderRadius:20,padding:36,boxShadow:"0 24px 80px rgba(0,0,0,.6)",
      animation:"fadeUp .5s ease"}}>
      <button onClick={onBack} style={{position:"absolute",top:14,left:14,background:"rgba(255,255,255,.06)",
        border:"1px solid var(--border)",color:"var(--muted)",fontSize:11,padding:"4px 10px",
        borderRadius:7,cursor:"pointer",fontFamily:"Cairo,sans-serif"}}>← رجوع</button>

      <div style={{textAlign:"center",marginBottom:24}}>
        <div style={{fontSize:40,marginBottom:10}}>{company.icon}</div>
        <div style={{fontSize:16,fontWeight:900,marginBottom:4,
          background:"linear-gradient(135deg,#fff,var(--pg))",
          WebkitBackgroundClip:"text",WebkitTextFillColor:"transparent"}}>BE Unlimited ERP</div>
        <div style={{fontSize:12,color:"var(--muted)"}}>تسجيل دخول تجريبي</div>
      </div>

      <div style={{display:"flex",alignItems:"center",gap:10,padding:"10px 14px",marginBottom:20,
        background:`${company.color}10`,border:`1px solid ${company.color}25`,borderRadius:10}}>
        <span style={{fontSize:20}}>{company.icon}</span>
        <div style={{flex:1}}>
          <div style={{fontSize:12,fontWeight:700}}>{company.name}</div>
          <div style={{fontSize:10,color:"var(--muted)"}}>{company.sector} · {company.plan}</div>
        </div>
        <div style={{width:8,height:8,borderRadius:"50%",background:"var(--ok)",animation:"pulse 2s infinite"}}/>
      </div>

      {err&&<div style={{padding:"10px 14px",marginBottom:14,borderRadius:9,
        background:"rgba(255,61,90,.1)",border:"1px solid rgba(255,61,90,.3)",
        color:"var(--err)",fontSize:12,animation:"fadeUp .3s ease"}}>⚠️ {err}</div>}

      <div style={{marginBottom:12}}>
        <label style={{fontSize:11,color:"var(--muted)",fontWeight:600,display:"block",marginBottom:5}}>👤 اسم المستخدم</label>
        <input value={user} onChange={e=>setUser(e.target.value)}
          placeholder="أدخل اسم المستخدم..."
          onFocus={()=>setFocused("u")} onBlur={()=>setFocused("")}
          onKeyDown={e=>e.key==="Enter"&&login()}
          style={{width:"100%",background:"rgba(255,255,255,.04)",
            border:`1px solid ${focused==="u"?company.color:"var(--border)"}`,
            borderRadius:10,padding:"10px 14px",color:"var(--text)",fontSize:13,
            fontFamily:"Cairo,sans-serif",outline:"none",direction:"rtl",transition:"all .2s",
            boxShadow:focused==="u"?`0 0 0 3px ${company.color}20`:"none"}}/>
      </div>

      <div style={{marginBottom:20}}>
        <label style={{fontSize:11,color:"var(--muted)",fontWeight:600,display:"block",marginBottom:5}}>🔒 كلمة المرور</label>
        <div style={{position:"relative"}}>
          <input type={showPass?"text":"password"} value={pass} onChange={e=>setPass(e.target.value)}
            placeholder="demo2026"
            onFocus={()=>setFocused("p")} onBlur={()=>setFocused("")}
            onKeyDown={e=>e.key==="Enter"&&login()}
            style={{width:"100%",background:"rgba(255,255,255,.04)",
              border:`1px solid ${focused==="p"?company.color:"var(--border)"}`,
              borderRadius:10,padding:"10px 44px 10px 14px",color:"var(--text)",fontSize:13,
              fontFamily:"Cairo,sans-serif",outline:"none",direction:"rtl",transition:"all .2s",
              boxShadow:focused==="p"?`0 0 0 3px ${company.color}20`:"none"}}/>
          <button onClick={()=>setShowPass(s=>!s)} style={{position:"absolute",left:12,top:"50%",
            transform:"translateY(-50%)",background:"none",border:"none",cursor:"pointer",
            color:"var(--muted)",fontSize:14,padding:4}}>{showPass?"🙈":"👁️"}</button>
        </div>
      </div>

      <button onClick={login} disabled={loading}
        style={{width:"100%",padding:13,borderRadius:11,border:"none",cursor:"pointer",
          fontFamily:"Cairo,sans-serif",fontWeight:700,fontSize:14,
          background:loading?`${company.color}88`:company.color,color:"#fff",
          boxShadow:`0 4px 20px ${company.color}44`,display:"flex",alignItems:"center",
          justifyContent:"center",gap:8}}>
        {loading?<><div style={{width:16,height:16,borderRadius:"50%",border:"2px solid rgba(255,255,255,.3)",
          borderTopColor:"#fff",animation:"spin .8s linear infinite"}}/>جارٍ التحقق...</>:"دخول →"}
      </button>

      <div style={{marginTop:16,padding:"10px 14px",background:"rgba(255,255,255,.03)",
        border:"1px solid rgba(255,255,255,.07)",borderRadius:9}}>
        <div style={{fontSize:10,color:"var(--muted)",fontWeight:600,marginBottom:7}}>💡 حسابات تجريبية:</div>
        {company.users.map((u,i)=>(
          <div key={i} onClick={()=>{setUser(u.u);setPass(u.p);}}
            style={{fontSize:11,color:"var(--muted)",cursor:"pointer",padding:"3px 0",
              display:"flex",gap:6,alignItems:"center",transition:"color .15s"}}
            onMouseEnter={e=>e.currentTarget.style.color="var(--pg)"}
            onMouseLeave={e=>e.currentTarget.style.color="var(--muted)"}>
            <span style={{color:"var(--pg)"}}>▸</span>
            <span style={{fontWeight:700}}>{u.u}</span>
            <span style={{color:"var(--ok)",fontSize:10}}>← {u.role}</span>
          </div>
        ))}
      </div>
    </div>
  </div>;
}

// ═══════════════════════════════════════════════
//  ERP SYSTEM
// ═══════════════════════════════════════════════
const NAV=[
  {section:"الرئيسية",items:[{id:"dash",label:"لوحة التحكم",icon:"⊞"},{id:"reports",label:"التقارير",icon:"◈"}]},
  {section:"المالية",items:[{id:"accounts",label:"الحسابات",icon:"◉"},{id:"einvoice",label:"الفاتورة الإلكترونية",icon:"◑",badge:"جديد"}]},
  {section:"العمليات",items:[{id:"sales",label:"المبيعات",icon:"📈"},{id:"purchases",label:"المشتريات",icon:"🛒"},{id:"warehouse",label:"المخازن",icon:"📦"}]},
  {section:"الموارد البشرية",items:[{id:"hr",label:"الموظفون",icon:"👥"},{id:"payroll",label:"الرواتب",icon:"💵"}]},
  {section:"الأسطول",items:[{id:"fleet",label:"إدارة الأسطول",icon:"🚚"},{id:"deliveries",label:"التوصيلات",icon:"📍"}]},
  {section:"الذكاء الاصطناعي",items:[{id:"ai",label:"تحليل ذكي",icon:"🤖",badge:"AI"}]},
];

function Dashboard({data,isMob}){
  const {kpis,alerts,chart}=data;
  const [bars,setBars]=useState(false);
  useEffect(()=>{const t=setTimeout(()=>setBars(true),300);return()=>clearTimeout(t);},[]);

  const kpiList=[
    {label:"إيرادات الشهر",value:`${(kpis.revenue_month/1000).toFixed(0)}K`,unit:"جنيه",chg:`+${kpis.growth_mom.toFixed(1)}٪`,up:kpis.growth_mom>0,icon:"💰",color:"#38a3ff",pct:78},
    {label:"فواتير اليوم",  value:kpis.invoices_today,unit:"فاتورة",chg:"+٧.٢٪",up:true,icon:"🧾",color:"#00c896",pct:63},
    {label:"مديونية عملاء", value:`${(kpis.outstanding/1000).toFixed(0)}K`,unit:"جنيه",chg:"-٢.١٪",up:false,icon:"💳",color:"#ffaa00",pct:55},
    {label:"السيولة الكلية", value:`${((kpis.cash+kpis.bank)/1000).toFixed(0)}K`,unit:"جنيه",chg:"+٤.٨٪",up:true,icon:"🏦",color:"#a855f7",pct:72},
    {label:"موظفون نشطون",  value:kpis.employees_active,unit:"موظف",chg:"٠٪",up:true,icon:"👥",color:"#ec4899",pct:90},
    {label:"قيمة المخزون",  value:`${(kpis.stock_value/1000).toFixed(0)}K`,unit:"جنيه",chg:"+١.٢٪",up:true,icon:"📦",color:"#ef4444",pct:67},
  ];

  return <div style={{display:"flex",flexDirection:"column",gap:16}}>
    <div style={{display:"grid",gridTemplateColumns:isMob?"1fr 1fr":"repeat(6,1fr)",gap:12}}>
      {kpiList.map((k,i)=>(
        <Card key={i} delay={i*0.05} style={{padding:14}}>
          <div style={{position:"absolute",top:0,right:0,width:"100%",height:2,background:k.color,boxShadow:`0 0 8px ${k.color}`}}/>
          <div style={{display:"flex",justifyContent:"space-between",marginBottom:8}}>
            <span style={{fontSize:20}}>{k.icon}</span>
            <span style={{fontSize:10,fontWeight:700,padding:"2px 7px",borderRadius:10,
              background:k.up?"rgba(0,200,150,.15)":"rgba(255,61,90,.15)",
              color:k.up?"var(--ok)":"var(--err)"}}>{k.chg}</span>
          </div>
          <div style={{fontSize:isMob?16:20,fontWeight:900,marginBottom:2}}>{k.value}</div>
          <div style={{fontSize:10,color:"var(--muted)",marginBottom:8}}>{k.label}</div>
          <ProgressBar pct={k.pct} color={k.color}/>
        </Card>
      ))}
    </div>

    <div style={{display:"grid",gridTemplateColumns:isMob?"1fr":"1fr 280px",gap:14}}>
      <Card delay={0.35}>
        <div style={{fontSize:13,fontWeight:700,marginBottom:14}}>📊 الأداء المالي الشهري</div>
        <div style={{display:"flex",alignItems:"flex-end",gap:8,height:110}}>
          {chart.map((d,i)=>(
            <div key={i} style={{flex:1,display:"flex",flexDirection:"column",alignItems:"center",gap:3}}>
              <div style={{display:"flex",gap:2,alignItems:"flex-end",height:90,width:"100%"}}>
                <div style={{flex:1,borderRadius:"3px 3px 0 0",background:"linear-gradient(180deg,#38a3ff,#1a6bff)",
                  height:bars?`${(d.sales/Math.max(...chart.map(x=>x.sales)))*88}px`:"0px",
                  transition:`height .9s cubic-bezier(.25,1,.5,1) ${i*0.07}s`}}/>
                <div style={{flex:1,borderRadius:"3px 3px 0 0",background:"linear-gradient(180deg,#ffb347,#ff8c00)",
                  height:bars?`${(d.purchases/Math.max(...chart.map(x=>x.sales)))*88}px`:"0px",
                  transition:`height .9s cubic-bezier(.25,1,.5,1) ${i*0.07+0.04}s`}}/>
              </div>
              {!isMob&&<span style={{fontSize:9,color:"var(--muted)"}}>{d.month}</span>}
            </div>
          ))}
        </div>
        <div style={{display:"flex",gap:14,marginTop:8}}>
          {[["#38a3ff","المبيعات"],["#ff8c00","المشتريات"]].map(([c,l])=>(
            <div key={l} style={{display:"flex",alignItems:"center",gap:5,fontSize:11,color:"var(--muted)"}}>
              <div style={{width:8,height:8,borderRadius:2,background:c}}/>{l}
            </div>
          ))}
        </div>
      </Card>

      {!isMob&&<Card delay={0.4}>
        <div style={{fontSize:13,fontWeight:700,marginBottom:12}}>🔔 التنبيهات</div>
        {alerts.map((a,i)=>(
          <div key={i} style={{display:"flex",gap:8,padding:"7px 0",
            borderBottom:i<alerts.length-1?"1px solid rgba(255,255,255,.04)":"none",alignItems:"flex-start"}}>
            <div style={{width:30,height:30,borderRadius:8,flexShrink:0,
              background:a.sev==="critical"?"rgba(255,61,90,.12)":a.sev==="high"?"rgba(255,170,0,.12)":"rgba(26,107,255,.1)",
              display:"flex",alignItems:"center",justifyContent:"center",fontSize:14}}>{a.icon}</div>
            <div style={{flex:1}}>
              <div style={{fontSize:11,fontWeight:600,marginBottom:2}}>{a.title}</div>
              <div style={{fontSize:10,color:"var(--muted)"}}>{a.msg}</div>
            </div>
          </div>
        ))}
      </Card>}
    </div>

    <Card delay={0.5}>
      <div style={{fontSize:13,fontWeight:700,marginBottom:14}}>📋 آخر الفواتير</div>
      <Table cols={[
        {key:"invoice_number",label:"الرقم",render:v=><span style={{color:"var(--pg)",fontWeight:700}}>{v}</span>},
        {key:"customer",label:"العميل"},
        ...(isMob?[]:[{key:"issue_date",label:"التاريخ"}]),
        {key:"total",label:"الإجمالي",render:v=><span style={{fontWeight:700,color:"var(--ok)"}}>{v.toLocaleString()} ج</span>},
        {key:"status",label:"الحالة",render:v=><Badge status={v}/>},
      ]} rows={data.invoices.slice(0,8)}/>
    </Card>
  </div>;
}

function SalesPage({data,isMob}){
  const [search,setSearch]=useState("");
  const [filter,setFilter]=useState("all");
  const invoices=data.invoices.filter(i=>(filter==="all"||i.status===filter)&&
    (i.invoice_number.includes(search)||i.customer.includes(search)));
  const total_rev=data.invoices.reduce((s,i)=>s+i.total,0);
  const collected=data.invoices.reduce((s,i)=>s+i.paid_amount,0);

  return <div style={{display:"flex",flexDirection:"column",gap:16}}>
    <div style={{display:"grid",gridTemplateColumns:isMob?"1fr 1fr":"repeat(4,1fr)",gap:12}}>
      {[{l:"إجمالي الإيرادات",v:`${(total_rev/1000).toFixed(0)}K جنيه`,c:"#38a3ff",i:"💰"},
        {l:"المحصّل",v:`${(collected/1000).toFixed(0)}K جنيه`,c:"#00c896",i:"✅"},
        {l:"المتبقي",v:`${((total_rev-collected)/1000).toFixed(0)}K جنيه`,c:"#ffaa00",i:"⏳"},
        {l:"فواتير متأخرة",v:data.invoices.filter(i=>i.status==="overdue").length,c:"#ff3d5a",i:"⚠️"}]
      .map((k,i)=><Card key={i} delay={i*0.06} style={{padding:14}}>
        <div style={{display:"flex",alignItems:"center",gap:10}}>
          <span style={{fontSize:22}}>{k.i}</span>
          <div><div style={{fontSize:16,fontWeight:900,color:k.c}}>{k.v}</div>
            <div style={{fontSize:10,color:"var(--muted)"}}>{k.l}</div></div>
        </div>
      </Card>)}
    </div>
    <Card delay={0.3}>
      <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",marginBottom:14,flexWrap:"wrap",gap:8}}>
        <span style={{fontSize:13,fontWeight:700}}>🧾 فواتير المبيعات</span>
        <div style={{display:"flex",gap:8,flexWrap:"wrap"}}>
          <Search value={search} onChange={e=>setSearch(e.target.value)} placeholder="بحث..."/>
          <select value={filter} onChange={e=>setFilter(e.target.value)}
            style={{background:"var(--d3)",border:"1px solid var(--border)",borderRadius:8,
              padding:"7px 12px",color:"var(--text)",fontSize:12,fontFamily:"Cairo,sans-serif",outline:"none"}}>
            <option value="all">كل الحالات</option>
            <option value="paid">مدفوعة</option>
            <option value="issued">صادرة</option>
            <option value="overdue">متأخرة</option>
          </select>
          <Btn>＋ فاتورة جديدة</Btn>
        </div>
      </div>
      <Table cols={[
        {key:"invoice_number",label:"الرقم",render:v=><span style={{color:"var(--pg)",fontWeight:700}}>{v}</span>},
        {key:"customer",label:"العميل"},
        ...(isMob?[]:[{key:"issue_date",label:"التاريخ"}]),
        {key:"total",label:"الإجمالي",render:v=><span style={{fontWeight:700,color:"var(--ok)"}}>{v.toLocaleString()}</span>},
        {key:"paid_amount",label:"المحصّل",render:v=><span style={{color:"var(--muted)"}}>{v.toLocaleString()}</span>},
        {key:"status",label:"الحالة",render:v=><Badge status={v}/>},
        {key:"_",label:"",render:(_,r)=><Btn variant="secondary" size="sm">طباعة</Btn>},
      ]} rows={invoices.slice(0,20)}/>
    </Card>
  </div>;
}

function WarehousePage({data,isMob}){
  const [search,setSearch]=useState("");
  const [filter,setFilter]=useState("all");
  const products=data.products.filter(p=>(filter==="all"||p.status===filter)&&p.name.includes(search));
  const critical=data.products.filter(p=>p.status==="err");
  const warn=data.products.filter(p=>p.status==="warn");

  return <div style={{display:"flex",flexDirection:"column",gap:16}}>
    <div style={{display:"grid",gridTemplateColumns:isMob?"1fr 1fr":"repeat(4,1fr)",gap:12}}>
      {[{l:"إجمالي الأصناف",v:data.products.length,c:"#38a3ff",i:"📦"},
        {l:"أصناف حرجة",v:critical.length,c:"#ff3d5a",i:"🔴"},
        {l:"تحت الحد",v:warn.length,c:"#ffaa00",i:"⚠️"},
        {l:"قيمة المخزون",v:`${(data.products.reduce((s,p)=>s+p.stock_value,0)/1000).toFixed(0)}K`,c:"#00c896",i:"💰"}]
      .map((k,i)=><Card key={i} delay={i*0.06} style={{padding:14}}>
        <div style={{display:"flex",alignItems:"center",gap:10}}>
          <span style={{fontSize:22}}>{k.i}</span>
          <div><div style={{fontSize:18,fontWeight:900,color:k.c}}>{k.v}</div>
            <div style={{fontSize:10,color:"var(--muted)"}}>{k.l}</div></div>
        </div>
      </Card>)}
    </div>

    {critical.length>0&&<Card delay={0.2} style={{border:"1px solid rgba(255,61,90,.3)",background:"rgba(255,61,90,.05)"}}>
      <div style={{fontSize:12,fontWeight:700,color:"var(--err)",marginBottom:10}}>🔴 أصناف نفد مخزونها — يتطلب إعادة طلب فورية</div>
      <div style={{display:"flex",gap:8,flexWrap:"wrap"}}>
        {critical.map((p,i)=><span key={i} style={{padding:"4px 12px",borderRadius:20,
          background:"rgba(255,61,90,.15)",color:"var(--err)",fontSize:11,
          border:"1px solid rgba(255,61,90,.3)",fontWeight:600}}>{p.name}</span>)}
      </div>
    </Card>}

    <Card delay={0.3}>
      <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",marginBottom:14,flexWrap:"wrap",gap:8}}>
        <span style={{fontSize:13,fontWeight:700}}>📦 كشف المخزون</span>
        <div style={{display:"flex",gap:8}}>
          <Search value={search} onChange={e=>setSearch(e.target.value)} placeholder="بحث بالكود أو الاسم..."/>
          <select value={filter} onChange={e=>setFilter(e.target.value)}
            style={{background:"var(--d3)",border:"1px solid var(--border)",borderRadius:8,
              padding:"7px 12px",color:"var(--text)",fontSize:12,fontFamily:"Cairo,sans-serif",outline:"none"}}>
            <option value="all">الكل</option>
            <option value="ok">طبيعي</option>
            <option value="warn">تحذير</option>
            <option value="err">حرج</option>
          </select>
          <Btn>＋ إضافة</Btn>
        </div>
      </div>
      <Table cols={[
        {key:"sku",label:"الكود",render:v=><span style={{color:"var(--pg)",fontWeight:700,fontFamily:"monospace"}}>{v}</span>},
        {key:"name",label:"الصنف"},
        ...(isMob?[]:[{key:"category",label:"الفئة"}]),
        {key:"qty",label:"الكمية",render:(v,r)=><span style={{fontWeight:700,
          color:v===0?"var(--err)":v<=r.reorder_level?"var(--warn)":"var(--ok)"}}>{v}</span>},
        {key:"reorder_level",label:"الحد الأدنى"},
        {key:"sale_price",label:"السعر",render:v=><span style={{fontWeight:700}}>{v} ج</span>},
        {key:"status",label:"الحالة",render:v=><Badge status={v}/>},
        {key:"_",label:"",render:()=><Btn variant="secondary" size="sm">تعديل</Btn>},
      ]} rows={products}/>
    </Card>
  </div>;
}

function HRPage({data,isMob}){
  const [search,setSearch]=useState("");
  const emps=data.employees.filter(e=>e.full_name.includes(search)||e.department.includes(search));
  const active=data.employees.filter(e=>e.status==="active");
  const total_sal=active.reduce((s,e)=>s+e.total_package,0);

  return <div style={{display:"flex",flexDirection:"column",gap:16}}>
    <div style={{display:"grid",gridTemplateColumns:isMob?"1fr 1fr":"repeat(4,1fr)",gap:12}}>
      {[{l:"إجمالي الموظفين",v:data.employees.length,c:"#38a3ff",i:"👥"},
        {l:"نشطون",v:active.length,c:"#00c896",i:"✅"},
        {l:"في إجازة",v:data.employees.filter(e=>e.status==="leave").length,c:"#a855f7",i:"🏖️"},
        {l:"إجمالي الرواتب",v:`${(total_sal/1000).toFixed(0)}K جنيه`,c:"#ffaa00",i:"💵"}]
      .map((k,i)=><Card key={i} delay={i*0.06} style={{padding:14}}>
        <div style={{display:"flex",alignItems:"center",gap:10}}>
          <span style={{fontSize:22}}>{k.i}</span>
          <div><div style={{fontSize:16,fontWeight:900,color:k.c}}>{k.v}</div>
            <div style={{fontSize:10,color:"var(--muted)"}}>{k.l}</div></div>
        </div>
      </Card>)}
    </div>
    <Card delay={0.3}>
      <div style={{display:"flex",alignItems:"center",justifyContent:"space-between",marginBottom:14,flexWrap:"wrap",gap:8}}>
        <span style={{fontSize:13,fontWeight:700}}>👥 سجل الموظفين</span>
        <div style={{display:"flex",gap:8}}><Search value={search} onChange={e=>setSearch(e.target.value)}/><Btn>＋ موظف جديد</Btn></div>
      </div>
      <Table cols={[
        {key:"emp_code",label:"الكود",render:v=><span style={{color:"var(--pg)",fontWeight:700}}>{v}</span>},
        {key:"full_name",label:"الاسم"},
        ...(isMob?[]:[{key:"department",label:"القسم"},{key:"position",label:"المنصب"}]),
        {key:"total_package",label:"الراتب الكلي",render:v=><span style={{fontWeight:700,color:"var(--ok)"}}>{v.toLocaleString()} ج</span>},
        {key:"status",label:"الحالة",render:v=><Badge status={v}/>},
        {key:"_",label:"",render:()=><Btn variant="secondary" size="sm">ملف</Btn>},
      ]} rows={emps}/>
    </Card>
  </div>;
}

function FleetPage({data,isMob}){
  const fleet=data.fleet;
  if(!fleet||fleet.length===0) return <Card><div style={{textAlign:"center",padding:40,color:"var(--muted)"}}>لا يوجد أسطول مسجل في هذه الشركة</div></Card>;
  const active=fleet.filter(v=>v.status==="active");

  return <div style={{display:"flex",flexDirection:"column",gap:16}}>
    <div style={{display:"grid",gridTemplateColumns:isMob?"1fr 1fr":"repeat(5,1fr)",gap:12}}>
      {[{l:"إجمالي",v:fleet.length,c:"#38a3ff",i:"🚚"},
        {l:"في التوزيع",v:active.length,c:"#00c896",i:"🟢"},
        {l:"صيانة",v:fleet.filter(v=>v.status==="maintenance").length,c:"#ffaa00",i:"🔧"},
        {l:"متوقفة",v:fleet.filter(v=>v.status==="idle").length,c:"#ff3d5a",i:"🔴"},
        {l:"توصيلات اليوم",v:fleet.reduce((s,v)=>s+v.deliveries,0),c:"#a855f7",i:"📦"}]
      .map((k,i)=><Card key={i} delay={i*0.06} style={{padding:14}}>
        <div style={{display:"flex",alignItems:"center",gap:8}}>
          <span style={{fontSize:22}}>{k.i}</span>
          <div><div style={{fontSize:18,fontWeight:900,color:k.c}}>{k.v}</div>
            <div style={{fontSize:10,color:"var(--muted)"}}>{k.l}</div></div>
        </div>
      </Card>)}
    </div>
    <Card delay={0.3}>
      <div style={{fontSize:13,fontWeight:700,marginBottom:14}}>🚚 حالة الأسطول التفصيلية</div>
      <Table cols={[
        {key:"code",label:"المركبة",render:v=><span style={{color:"var(--pg)",fontWeight:700}}>{v}</span>},
        ...(isMob?[]:[{key:"plate",label:"اللوحة"},{key:"type",label:"النوع"}]),
        {key:"driver",label:"السائق"},
        {key:"area",label:"المنطقة"},
        {key:"deliveries",label:"توصيلات",render:v=><span style={{fontWeight:700,color:"var(--ok)"}}>{v}</span>},
        {key:"fuel",label:"وقود",render:v=><div style={{display:"flex",alignItems:"center",gap:6,minWidth:80}}>
          <div style={{flex:1,height:5,background:"rgba(255,255,255,.07)",borderRadius:3,overflow:"hidden"}}>
            <div style={{height:"100%",width:`${v}%`,background:v<30?"var(--err)":v<60?"var(--warn)":"var(--ok)",borderRadius:3}}/>
          </div><span style={{fontSize:10}}>{v}٪</span></div>},
        {key:"status",label:"الحالة",render:v=><Badge status={v}/>},
      ]} rows={fleet.map(v=>({code:v.code,plate:v.plate_number,type:v.vehicle_type,
        driver:v.driver,area:v.area||"—",deliveries:v.deliveries,fuel:v.fuel_level,status:v.status}))}/>
    </Card>
  </div>;
}

function AIPage({data,isMob}){
  const {kpis,products}=data;
  const critical=products.filter(p=>p.status==="err");
  const warn_p=products.filter(p=>p.status==="warn");
  const [asking,setAsking]=useState(false);
  const [answer,setAnswer]=useState("");
  const [question,setQuestion]=useState("");

  const ask=async()=>{
    if(!question.trim())return;
    setAsking(true);setAnswer("");
    const ctx={
      sales:{revenue_month:kpis.revenue_month,outstanding:kpis.outstanding,growth:kpis.growth_mom},
      stock:{critical:critical.length,warning:warn_p.length,value:kpis.stock_value},
      hr:{employees_active:kpis.employees_active,total_salaries:kpis.total_salaries},
      cash:{cash:kpis.cash,bank:kpis.bank,total:kpis.cash+kpis.bank},
      fleet:{active:kpis.fleet_active,total:kpis.fleet_total},
    };
    try{
      const res=await fetch(API,{method:"POST",headers:{"Content-Type":"application/json","anthropic-version":"2023-06-01"},
        body:JSON.stringify({model:"claude-sonnet-4-20250514",max_tokens:400,
          system:"أنت مساعد ERP ذكي متخصص في المحاسبة المصرية والإدارة. أجب بالعربية بإيجاز ودقة بناءً على البيانات المتاحة فقط.",
          messages:[{role:"user",content:`البيانات:\n${JSON.stringify(ctx,null,2)}\n\nالسؤال: ${question}`}]})});
      const d=await res.json();
      setAnswer(d.content?.[0]?.text||"تعذّر الحصول على إجابة");
    }catch{setAnswer("المساعد الذكي غير متاح حالياً — تأكد من الاتصال");}
    setAsking(false);
  };

  const quickQs=["كام إجمالي المبيعات الشهر ده؟","المخزون في خطر؟","السيولة النقدية كيف؟","أي منتج على وشك ينفد؟"];

  return <div style={{display:"flex",flexDirection:"column",gap:16}}>
    <div style={{display:"grid",gridTemplateColumns:isMob?"1fr":"1fr 1fr 1fr",gap:14}}>
      <Card delay={0}>
        <div style={{fontSize:12,fontWeight:700,color:"var(--pg)",marginBottom:10}}>🤖 AI — 01 توقع المبيعات</div>
        <div style={{fontSize:22,fontWeight:900,color:"var(--pg)",marginBottom:4}}>{(kpis.revenue_month*1.18/1000).toFixed(0)}K جنيه</div>
        <div style={{fontSize:11,color:"var(--muted)",marginBottom:10}}>توقع الشهر القادم — دقة ٩١٪</div>
        <div style={{padding:"8px 12px",background:"rgba(26,107,255,.06)",border:"1px solid rgba(26,107,255,.15)",borderRadius:8,fontSize:11,fontFamily:"monospace",color:"var(--pg)"}}>
          📈 نمو متوقع {kpis.growth_mom.toFixed(1)}٪ بناءً على نمط المبيعات
        </div>
      </Card>
      <Card delay={0.1}>
        <div style={{fontSize:12,fontWeight:700,color:"var(--warn)",marginBottom:10}}>⚠️ AI — 02 ذكاء المخزون</div>
        <div style={{fontSize:22,fontWeight:900,color:critical.length>0?"var(--err)":"var(--ok)",marginBottom:4}}>
          {critical.length} أصناف حرجة
        </div>
        <div style={{fontSize:11,color:"var(--muted)",marginBottom:10}}>{warn_p.length} أصناف تحت الحد الأدنى</div>
        {critical.slice(0,2).map((p,i)=><div key={i} style={{padding:"6px 10px",background:"rgba(255,61,90,.08)",
          borderRadius:7,fontSize:11,color:"var(--err)",marginBottom:6}}>
          🔴 {p.name} — ٠ وحدات — اطلب {p.reorder_level*2} وحدة
        </div>)}
      </Card>
      <Card delay={0.2}>
        <div style={{fontSize:12,fontWeight:700,color:"var(--ok)",marginBottom:10}}>💡 AI — 03 تنبيهات ذكية</div>
        <div style={{display:"flex",flexDirection:"column",gap:8}}>
          {[{icon:"💰",text:`السيولة: ${((kpis.cash+kpis.bank)/1000).toFixed(0)}K جنيه — كافية لـ ٣+ أشهر`,c:"var(--ok)"},
            {icon:"📅",text:"موعد ض.ق.م — ١٥ مايو — ٥ أيام متبقية",c:"var(--warn)"},
            {icon:"📈",text:`نمو ${kpis.growth_mom.toFixed(1)}٪ — أداء ${kpis.growth_mom>10?"ممتاز":kpis.growth_mom>0?"جيد":"يحتاج مراجعة"}`,c:kpis.growth_mom>0?"var(--ok)":"var(--err)"},
          ].map((a,i)=><div key={i} style={{display:"flex",gap:7,alignItems:"center",fontSize:11}}>
            <span>{a.icon}</span><span style={{color:a.c}}>{a.text}</span>
          </div>)}
        </div>
      </Card>
    </div>

    <Card delay={0.3}>
      <div style={{fontSize:13,fontWeight:700,marginBottom:14}}>💬 اسأل المساعد الذكي</div>
      <div style={{display:"flex",gap:8,flexWrap:"wrap",marginBottom:12}}>
        {quickQs.map((q,i)=><button key={i} onClick={()=>setQuestion(q)}
          style={{padding:"5px 12px",background:"rgba(26,107,255,.08)",border:"1px solid rgba(26,107,255,.2)",
            borderRadius:20,color:"var(--pg)",fontSize:11,cursor:"pointer",fontFamily:"Cairo,sans-serif"}}>
          {q}
        </button>)}
      </div>
      <div style={{display:"flex",gap:8}}>
        <input value={question} onChange={e=>setQuestion(e.target.value)}
          placeholder='مثال: "كام مديونية العملاء فوق ٩٠ يوم؟"'
          onKeyDown={e=>e.key==="Enter"&&ask()}
          style={{flex:1,background:"rgba(255,255,255,.04)",border:"1px solid var(--border)",
            borderRadius:10,padding:"10px 14px",color:"var(--text)",fontSize:13,
            fontFamily:"Cairo,sans-serif",outline:"none",direction:"rtl"}}/>
        <Btn onClick={ask} style={{flexShrink:0,padding:"10px 20px"}}>
          {asking?<div style={{width:14,height:14,borderRadius:"50%",border:"2px solid rgba(255,255,255,.3)",
            borderTopColor:"#fff",animation:"spin .8s linear infinite"}}/>:"إرسال"}
        </Btn>
      </div>
      {answer&&<div style={{marginTop:14,padding:"14px 16px",background:"rgba(26,107,255,.06)",
        border:"1px solid rgba(26,107,255,.2)",borderRadius:10,fontSize:13,
        lineHeight:1.7,animation:"fadeUp .4s ease"}}>{answer}</div>}
    </Card>
  </div>;
}

function PayrollPage({data,isMob}){
  const active=data.employees.filter(e=>e.status==="active");
  const payroll=active.map(e=>{
    const gross=e.total_package;
    const si=Math.round(e.base_salary*0.11);
    const taxable=gross-si-1250;
    const tax=Math.max(0,Math.round(taxable*0.10));
    return {...e,gross,social_insurance:si,income_tax:tax,net:gross-si-tax};
  });
  const totals={gross:payroll.reduce((s,e)=>s+e.gross,0),net:payroll.reduce((s,e)=>s+e.net,0),
    tax:payroll.reduce((s,e)=>s+e.income_tax,0),si:payroll.reduce((s,e)=>s+e.social_insurance,0)};

  return <div style={{display:"flex",flexDirection:"column",gap:16}}>
    <div style={{display:"grid",gridTemplateColumns:isMob?"1fr 1fr":"repeat(4,1fr)",gap:12}}>
      {[{l:"إجمالي الرواتب",v:`${(totals.gross/1000).toFixed(0)}K`,c:"#38a3ff",i:"💰"},
        {l:"صافي الصرف",v:`${(totals.net/1000).toFixed(0)}K`,c:"#00c896",i:"💵"},
        {l:"ضريبة الدخل",v:`${(totals.tax/1000).toFixed(1)}K`,c:"#ffaa00",i:"📋"},
        {l:"تأمينات اجتماعية",v:`${(totals.si/1000).toFixed(1)}K`,c:"#a855f7",i:"🔐"}]
      .map((k,i)=><Card key={i} delay={i*0.06} style={{padding:14}}>
        <div style={{display:"flex",alignItems:"center",gap:8}}>
          <span style={{fontSize:22}}>{k.i}</span>
          <div><div style={{fontSize:16,fontWeight:900,color:k.c}}>{k.v} جنيه</div>
            <div style={{fontSize:10,color:"var(--muted)"}}>{k.l}</div></div>
        </div>
      </Card>)}
    </div>
    <Card delay={0.3}>
      <div style={{display:"flex",justifyContent:"space-between",alignItems:"center",marginBottom:14}}>
        <span style={{fontSize:13,fontWeight:700}}>💵 كشف رواتب {new Date().toLocaleString("ar-EG",{month:"long",year:"numeric"})}</span>
        <Btn>📤 تصدير Excel</Btn>
      </div>
      <Table cols={[
        {key:"emp_code",label:"كود",render:v=><span style={{color:"var(--pg)",fontWeight:700}}>{v}</span>},
        {key:"full_name",label:"الاسم"},
        ...(isMob?[]:[{key:"department",label:"القسم"}]),
        {key:"gross",label:"الإجمالي",render:v=><span style={{fontWeight:700}}>{v.toLocaleString()}</span>},
        {key:"social_insurance",label:"تأمينات",render:v=><span style={{color:"var(--muted)"}}>{v.toLocaleString()}</span>},
        {key:"income_tax",label:"ضريبة دخل",render:v=><span style={{color:"var(--warn)"}}>{v.toLocaleString()}</span>},
        {key:"net",label:"الصافي",render:v=><span style={{fontWeight:900,color:"var(--ok)"}}>{v.toLocaleString()}</span>},
      ]} rows={payroll}/>
    </Card>
  </div>;
}

function GenericPage({title,icon}){
  return <Card><div style={{textAlign:"center",padding:"48px 20px"}}>
    <div style={{fontSize:52,marginBottom:14}}>{icon}</div>
    <h2 style={{fontSize:18,fontWeight:900,marginBottom:8}}>{title}</h2>
    <p style={{fontSize:13,color:"var(--muted)",maxWidth:400,margin:"0 auto 24px"}}>هذه الوحدة متاحة في النسخة الكاملة</p>
    <Btn>🚀 احجز عرضاً لرؤية الوحدة كاملة</Btn>
  </div></Card>;
}

// ═══════════════════════════════════════════════
//  SIDEBAR + TOPBAR
// ═══════════════════════════════════════════════
function Sidebar({page,setPage,company,collapsed,setCollapsed,isMob,mobOpen,setMobOpen,onLogout}){
  const c=company?.color||"var(--p)";
  const show=isMob?mobOpen:!collapsed;

  return <>
    {isMob&&mobOpen&&<div onClick={()=>setMobOpen(false)}
      style={{position:"fixed",inset:0,background:"rgba(0,0,0,.7)",zIndex:199}}/>}
    <aside style={{position:"fixed",right:0,top:0,height:"100vh",
      width:isMob?(mobOpen?240:0):(collapsed?60:240),
      background:"linear-gradient(180deg,rgba(6,14,28,.99),rgba(10,20,36,.99))",
      borderLeft:`1px solid ${c}33`,display:"flex",flexDirection:"column",
      zIndex:200,transition:"width .25s ease",overflow:"hidden",
      boxShadow:"-4px 0 20px rgba(0,0,0,.5)"}}>

      <div style={{padding:show?"14px":"12px 0",borderBottom:`1px solid ${c}22`,
        display:"flex",alignItems:"center",gap:10,cursor:"pointer",
        justifyContent:show?"flex-start":"center",flexShrink:0,minHeight:64}}
        onClick={()=>isMob?setMobOpen(false):setCollapsed(c=>!c)}>
        <div style={{width:36,height:36,borderRadius:10,background:`${c}20`,
          border:`1px solid ${c}40`,display:"flex",alignItems:"center",justifyContent:"center",
          fontSize:20,flexShrink:0}}>{company?.icon||"🏢"}</div>
        {show&&<div>
          <div style={{fontSize:11,fontWeight:700,color:c,whiteSpace:"nowrap",overflow:"hidden",
            maxWidth:150,textOverflow:"ellipsis"}}>{company?.name}</div>
          <div style={{fontSize:9,color:"var(--muted)"}}>{company?.plan}</div>
        </div>}
      </div>

      <div style={{flex:1,overflowY:"auto",padding:"4px 0"}}>
        {NAV.map(({section,items})=>(
          <div key={section}>
            {show&&<div style={{fontSize:9,color:"var(--muted)",letterSpacing:3,textTransform:"uppercase",
              padding:"10px 16px 3px",fontWeight:700}}>{section}</div>}
            {items.map(item=>(
              <div key={item.id} onClick={()=>{setPage(item.id);isMob&&setMobOpen(false);}}
                style={{display:"flex",alignItems:"center",gap:show?10:0,
                  padding:show?"7px 16px":"9px 0",cursor:"pointer",transition:"all .18s",
                  borderRight:page===item.id?`3px solid ${c}`:"3px solid transparent",
                  background:page===item.id?`${c}18`:"transparent",
                  color:page===item.id?c:"var(--muted)",fontSize:12,fontWeight:page===item.id?700:400,
                  justifyContent:show?"flex-start":"center"}}
                onMouseEnter={e=>{if(page!==item.id){e.currentTarget.style.background="rgba(26,107,255,.07)";e.currentTarget.style.color="var(--text)";}}}
                onMouseLeave={e=>{if(page!==item.id){e.currentTarget.style.background="transparent";e.currentTarget.style.color="var(--muted)";}}}>
                <span style={{fontSize:14,flexShrink:0}}>{item.icon}</span>
                {show&&<span style={{flex:1}}>{item.label}</span>}
                {show&&item.badge&&<span style={{background:item.badge==="AI"?"rgba(168,85,247,.3)":"rgba(26,107,255,.3)",
                  color:"#fff",fontSize:9,padding:"1px 6px",borderRadius:10,fontWeight:700}}>{item.badge}</span>}
              </div>
            ))}
          </div>
        ))}
      </div>

      {show&&<div style={{padding:12,borderTop:`1px solid ${c}22`,
        display:"flex",alignItems:"center",gap:8,flexShrink:0}}>
        <div style={{width:32,height:32,borderRadius:"50%",flexShrink:0,
          background:`linear-gradient(135deg,${c},${c}88)`,
          display:"flex",alignItems:"center",justifyContent:"center",fontWeight:700,fontSize:12}}>
          {company?.name?.[0]}
        </div>
        <div style={{flex:1,minWidth:0}}>
          <div style={{fontSize:11,fontWeight:700,whiteSpace:"nowrap",overflow:"hidden",textOverflow:"ellipsis"}}>
            {company?.name}
          </div>
          <div style={{fontSize:9,color:"var(--muted)"}}>Demo Mode</div>
        </div>
        <button onClick={onLogout} style={{background:"rgba(255,61,90,.1)",border:"1px solid rgba(255,61,90,.2)",
          color:"var(--err)",borderRadius:7,cursor:"pointer",fontSize:11,padding:"4px 8px",fontFamily:"Cairo,sans-serif"}}>⏻</button>
      </div>}
    </aside>
  </>;
}

// ═══════════════════════════════════════════════
//  APP SHELL
// ═══════════════════════════════════════════════
function ERPShell({company,user,data,onLogout}){
  const [page,setPage]=useState("dash");
  const [collapsed,setCollapsed]=useState(false);
  const [mobOpen,setMobOpen]=useState(false);
  const [isMob,setIsMob]=useState(window.innerWidth<=768);
  useEffect(()=>{const h=()=>setIsMob(window.innerWidth<=768);window.addEventListener("resize",h);return()=>window.removeEventListener("resize",h);},[]);
  const sidW=isMob?0:(collapsed?60:240);
  const allNav=NAV.flatMap(s=>s.items);
  const pageLabel=allNav.find(i=>i.id===page)?.label||"لوحة التحكم";

  const PAGES={
    dash:<Dashboard data={data} isMob={isMob}/>,
    sales:<SalesPage data={data} isMob={isMob}/>,
    warehouse:<WarehousePage data={data} isMob={isMob}/>,
    hr:<HRPage data={data} isMob={isMob}/>,
    payroll:<PayrollPage data={data} isMob={isMob}/>,
    fleet:<FleetPage data={data} isMob={isMob}/>,
    ai:<AIPage data={data} isMob={isMob}/>,
    reports:<GenericPage title="التقارير المالية" icon="📊"/>,
    accounts:<GenericPage title="الحسابات العامة" icon="◉"/>,
    einvoice:<GenericPage title="الفاتورة الإلكترونية" icon="🧾"/>,
    purchases:<GenericPage title="المشتريات" icon="🛒"/>,
    deliveries:<GenericPage title="التوصيلات" icon="📍"/>,
  };

  return <div style={{position:"fixed",inset:0,display:"flex",overflow:"hidden"}}>
    <Sidebar page={page} setPage={setPage} company={company} collapsed={collapsed}
      setCollapsed={setCollapsed} isMob={isMob} mobOpen={mobOpen} setMobOpen={setMobOpen} onLogout={onLogout}/>

    <div style={{marginRight:`${sidW}px`,flex:1,display:"flex",flexDirection:"column",
      transition:"margin-right .25s",overflow:"hidden",paddingBottom:isMob?58:0}}>

      {/* Topbar */}
      <div style={{background:"rgba(6,14,28,.96)",backdropFilter:"blur(16px)",
        borderBottom:`1px solid ${company.color}22`,
        padding:isMob?"10px 12px":"10px 20px",
        display:"flex",alignItems:"center",gap:10,flexShrink:0,zIndex:50}}>
        {isMob&&<button onClick={()=>setMobOpen(m=>!m)}
          style={{background:"none",border:"none",color:"var(--text)",fontSize:18,cursor:"pointer",padding:"4px 6px"}}>☰</button>}
        <div style={{flex:1}}>
          <h1 style={{fontSize:isMob?13:15,fontWeight:700}}>{pageLabel}</h1>
          {!isMob&&<p style={{fontSize:10,color:"var(--muted)"}}>
            {new Date().toLocaleDateString("ar-EG",{weekday:"long",month:"long",day:"numeric"})} · Demo Mode
          </p>}
        </div>
        <div style={{display:"flex",alignItems:"center",gap:6,padding:"4px 10px",
          background:"rgba(255,165,0,.08)",border:"1px solid rgba(255,165,0,.2)",borderRadius:8,fontSize:11,color:"#fbbf24"}}>
          ⚡ نسخة تجريبية
        </div>
        <a href="https://be-unlimited.com" target="_blank"
          style={{background:"var(--p)",color:"#fff",border:"none",borderRadius:8,padding:"7px 14px",
            fontSize:11,fontWeight:700,cursor:"pointer",textDecoration:"none",whiteSpace:"nowrap"}}>
          🚀 احجز الآن
        </a>
      </div>

      {/* Demo banner */}
      <div style={{background:"linear-gradient(90deg,rgba(26,107,255,.08),rgba(232,160,32,.05))",
        borderBottom:"1px solid rgba(26,107,255,.1)",padding:"7px 20px",
        display:"flex",alignItems:"center",justifyContent:"space-between",fontSize:11,flexShrink:0}}>
        <span style={{color:"var(--muted)"}}>🏢 <strong style={{color:"var(--text)"}}>{company.name}</strong> — {user.name} ({user.role})</span>
        <span style={{color:"var(--muted)"}}>البيانات تجريبية · تُعاد كل ٢٤ ساعة</span>
      </div>

      {/* Content */}
      <div style={{flex:1,overflowY:"auto",padding:isMob?"12px":"20px 22px"}}>
        {PAGES[page]||<GenericPage title={pageLabel} icon="📄"/>}
      </div>
    </div>

    {/* Mobile bottom nav */}
    {isMob&&<div style={{position:"fixed",bottom:0,left:0,right:0,zIndex:150,
      background:"rgba(6,14,28,.97)",backdropFilter:"blur(16px)",
      borderTop:`1px solid ${company.color}22`,display:"flex",padding:"5px 0 7px"}}>
      {[{id:"dash",l:"الرئيسية",i:"⊞"},{id:"sales",l:"مبيعات",i:"📈"},{id:"warehouse",l:"مخازن",i:"📦"},{id:"hr",l:"HR",i:"👥"},{id:"ai",l:"AI",i:"🤖"}]
      .map(item=>(
        <div key={item.id} onClick={()=>setPage(item.id)}
          style={{flex:1,display:"flex",flexDirection:"column",alignItems:"center",gap:2,
            cursor:"pointer",padding:"3px 0",color:page===item.id?company.color:"var(--muted)"}}>
          <span style={{fontSize:17}}>{item.i}</span>
          <span style={{fontSize:9,fontWeight:page===item.id?700:400}}>{item.l}</span>
          {page===item.id&&<div style={{width:14,height:2,background:company.color,borderRadius:1}}/>}
        </div>
      ))}
    </div>}
  </div>;
}

// ═══════════════════════════════════════════════
//  ROOT APP
// ═══════════════════════════════════════════════
export default function App(){
  const [screen,setScreen]=useState("select");   // select | login | erp
  const [selectedCompany,setSelectedCompany]=useState(null);
  const [loggedUser,setLoggedUser]=useState(null);
  const [companyData,setCompanyData]=useState(null);

  const handleSelectCompany=(c)=>{setSelectedCompany(c);setScreen("login");};
  const handleLogin=(u)=>{
    const data=buildCompanyData(selectedCompany);
    setCompanyData(data);
    setLoggedUser(u);
    setScreen("erp");
  };
  const handleLogout=()=>{setScreen("select");setSelectedCompany(null);setLoggedUser(null);setCompanyData(null);};

  return <>
    <style>{CSS}</style>
    <style>{`@keyframes logoGlow{0%,100%{filter:drop-shadow(0 0 10px rgba(56,163,255,.5))}50%{filter:drop-shadow(0 0 22px rgba(56,163,255,.9))}}`}</style>
    <div className="bg-grid" style={{position:"fixed",inset:0,pointerEvents:"none",zIndex:0,backgroundImage:"linear-gradient(rgba(26,107,255,.03) 1px,transparent 1px),linear-gradient(90deg,rgba(26,107,255,.03) 1px,transparent 1px)",backgroundSize:"44px 44px"}}/>
    <div style={{position:"fixed",inset:0,pointerEvents:"none",zIndex:0,background:"radial-gradient(ellipse 70% 50% at 15% 15%,rgba(26,107,255,.1) 0%,transparent 60%),radial-gradient(ellipse 50% 40% at 85% 85%,rgba(255,140,0,.07) 0%,transparent 55%)"}}/>
    {screen==="select"&&<CompanySelect onSelect={handleSelectCompany}/>}
    {screen==="login" &&<Login company={selectedCompany} onLogin={handleLogin} onBack={()=>setScreen("select")}/>}
    {screen==="erp"   &&<ERPShell company={selectedCompany} user={loggedUser} data={companyData} onLogout={handleLogout}/>}
  </>;
}
