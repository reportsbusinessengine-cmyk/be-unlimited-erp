import React, { useState, useEffect } from "react";
import api from "./api";

// ════════════════════════════════════════════════════════════
//  CSS STYLES
// ════════════════════════════════════════════════════════════
const CSS = `
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@300;400;600;700;900&display=swap');
*{margin:0;padding:0;box-sizing:border-box}
body{font-family:'Cairo',sans-serif;direction:rtl;background:#060e1c;color:#ddeeff;overflow:hidden}
.bg-layer{position:fixed;inset:0;pointer-events:none;background:radial-gradient(ellipse 80% 60% at 20% 20%,rgba(26,107,255,.13) 0%,transparent 60%)}
`;

const COMPANIES = [
  {id:"nile", name:"مجموعة النيل للتوزيع", logo:"🏢"},
  {id:"nour", name:"مستشفى النور الطبية", logo:"🏥"},
  {id:"build", name:"شركة المقاولات الحديثة", logo:"🏗️"},
  {id:"factory", name:"مصنع الإنتاج الشامل", logo:"🏭"}
];

// ════════════════════════════════════════════════════════════
//  COMPONENTS
// ════════════════════════════════════════════════════════════
function SplashScreen({onDone}) {
  useEffect(() => { const t = setTimeout(onDone, 2000); return () => clearTimeout(t); }, [onDone]);
  return <div style={{height:"100vh",display:"flex",alignItems:"center",justifyContent:"center"}}>جاري تحميل نظام BE Unlimited...</div>;
}

function CompanySelect({onSelect}) {
  return (
    <div style={{padding:40,display:"grid",gap:20,gridTemplateColumns:"repeat(auto-fit, minmax(200px, 1fr))"}}>
      {COMPANIES.map(c => (
        <div key={c.id} onClick={() => onSelect(c)} style={{background:"#101f35",padding:20,borderRadius:15,cursor:"pointer",border:"1px solid #1a6bff"}}>
          <div style={{fontSize:40}}>{c.logo}</div>
          <h3>{c.name}</h3>
        </div>
      ))}
    </div>
  );
}

function LoginScreen({company, onLogin, onBack}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const handleLogin = async () => {
    setLoading(true);
    try {
      // المسار هنا تم تعديله ليناسب baseURL في api.js
      const response = await api.post('/auth/login', { username, password, tenant_slug: company.id });
      localStorage.setItem('access_token', response.data.access_token);
      onLogin({...response.data.user, company});
    } catch (err) {
      setError("بيانات الدخول غير صحيحة");
      setLoading(false);
    }
  };

  return (
    <div style={{display:"flex",alignItems:"center",justifyContent:"center",height:"100vh"}}>
      <div style={{background:"#0b1727",padding:40,borderRadius:20,width:400}}>
        <h2>تسجيل الدخول - {company.name}</h2>
        {error && <p style={{color:"red"}}>{error}</p>}
        <input placeholder="اسم المستخدم" onChange={e=>setUsername(e.target.value)} style={{display:"block",width:"100%",padding:10,margin:"10px 0"}}/>
        <input type="password" placeholder="كلمة المرور" onChange={e=>setPassword(e.target.value)} style={{display:"block",width:"100%",padding:10,margin:"10px 0"}}/>
        <button onClick={handleLogin} style={{width:"100%",padding:10,background:"#1a6bff",color:"white",border:"none",borderRadius:5}}>
          {loading ? "جاري الدخول..." : "دخول"}
        </button>
        <button onClick={onBack} style={{marginTop:10,background:"transparent",color:"#6a8fb5",border:"none",cursor:"pointer"}}>رجوع</button>
      </div>
    </div>
  );
}

function WelcomeScreen({user, onLogout}) {
  return (
    <div style={{textAlign:"center",marginTop:100}}>
      <h1>أهلاً بك يا {user.name}</h1>
      <p>تم تسجيل الدخول بنجاح إلى {user.company.name}</p>
      <button onClick={onLogout} style={{marginTop:20, padding:10, cursor:'pointer', background:"#ff3d5a", color:"white", border:"none", borderRadius:5}}>تسجيل خروج</button>
    </div>
  );
}

// ════════════════════════════════════════════════════════════
//  MAIN APP
// ════════════════════════════════════════════════════════════
export default function App() {
  const [screen, setScreen] = useState("splash");
  const [selectedCompany, setSelectedCompany] = useState(null);
  const [user, setUser] = useState(null);

  // التحقق التلقائي من التوكن عند فتح التطبيق
  useEffect(() => {
    const token = localStorage.getItem('access_token');
    if (token) {
      // هنا يمكنك مستقبلاً إضافة طلب للباك إند للتأكد من صلاحية التوكن
      setScreen("welcome");
    }
  }, []);

  return (
    <>
      <style>{CSS}</style>
      <div className="bg-layer" />
      {screen === "splash" && <SplashScreen onDone={() => setScreen("company")} />}
      {screen === "company" && <CompanySelect onSelect={(c) => {setSelectedCompany(c); setScreen("login");}} />}
      {screen === "login" && <LoginScreen company={selectedCompany} onLogin={(u) => {setUser(u); setScreen("welcome");}} onBack={() => setScreen("company")} />}
      {screen === "welcome" && <WelcomeScreen user={user} onLogout={() => {localStorage.removeItem('access_token'); setScreen("company");}} />}
    </>
  );
}