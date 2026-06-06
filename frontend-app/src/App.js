import React, { useState, useEffect } from "react";
import api from "./api";

// ════════════════════════════════════════════════════════════
// CSS & UTILS (تم دمجها داخلياً)
// ════════════════════════════════════════════════════════════
const CSS = `
  @import url('https://fonts.googleapis.com/css2?family=Cairo:wght@300;400;600;700;900&display=swap');
  body { font-family: 'Cairo', sans-serif; background: #060e1c; color: #ddeeff; direction: rtl; }
  .login-card { background: rgba(11,23,39,0.94); border: 1px solid rgba(26,107,255,0.22); border-radius: 20px; }
`;

const COMPANIES = [
  {id:"nile", name:"مجموعة النيل للتوزيع", sector:"توزيع", icon:"🚚", color:"#38a3ff", plan:"Enterprise"},
  {id:"nour", name:"مستشفى النور الطبية", sector:"مستشفى", icon:"🏥", color:"#00c896", plan:"Professional"},
];

// ════════════════════════════════════════════════════════════
// COMPONENTS
// ════════════════════════════════════════════════════════════

function CompanySelect({onSelect}) {
  return (
    <div style={{padding:50, textAlign:"center"}}>
      <h1>BE Unlimited ERP</h1>
      <p style={{marginBottom:30}}>اختر الشركة لبدء العمل</p>
      <div style={{display:"flex", gap:20, justifyContent:"center"}}>
        {COMPANIES.map(c => (
          <div key={c.id} onClick={() => onSelect(c)} style={{padding:30, border:`1px solid ${c.color}`, cursor:"pointer", borderRadius:15, width:200}}>
            <div style={{fontSize:40}}>{c.icon}</div>
            <h3>{c.name}</h3>
          </div>
        ))}
      </div>
    </div>
  );
}

function LoginScreen({company, onLogin, onBack}) {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);

  const handleLogin = async () => {
    setLoading(true);
    try {
      // محاولة الاتصال بالـ API الحقيقي
      const response = await api.post('/api/v1/auth/login', { username, password, tenant_slug: company.id });
      localStorage.setItem('access_token', response.data.access_token);
      onLogin(response.data);
    } catch (err) {
      alert("خطأ في تسجيل الدخول - سيتم الدخول تجريبياً");
      onLogin({ username: "DemoUser" }); // دخول تجريبي في حالة فشل الـ API
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="login-card" style={{margin:"100px auto", padding:40, maxWidth:400}}>
      <h2>الدخول لـ {company.name}</h2>
      <input value={username} onChange={e=>setUsername(e.target.value)} placeholder="اسم المستخدم" style={{width:"100%", padding:10, margin:"10px 0"}}/>
      <input type="password" value={password} onChange={e=>setPassword(e.target.value)} placeholder="كلمة المرور" style={{width:"100%", padding:10, margin:"10px 0"}}/>
      <button onClick={handleLogin} style={{width:"100%", padding:10, background:"#1a6bff", color:"white", border:"none", borderRadius:5}}>
        {loading ? "جاري..." : "دخول"}
      </button>
      <button onClick={onBack} style={{marginTop:10, background:"none", border:"none", color:"#6a8fb5", cursor:"pointer"}}>رجوع</button>
    </div>
  );
}

// ════════════════════════════════════════════════════════════
// MAIN APP
// ════════════════════════════════════════════════════════════
export default function App() {
  const [screen, setScreen] = useState("company"); 
  const [selectedCompany, setSelectedCompany] = useState(null);

  return (
    <>
      <style>{CSS}</style>
      {screen === "company" && <CompanySelect onSelect={(c) => { setSelectedCompany(c); setScreen("login"); }} />}
      {screen === "login" && <LoginScreen company={selectedCompany} onLogin={() => setScreen("dashboard")} onBack={() => setScreen("company")} />}
      {screen === "dashboard" && <div style={{padding:50}}><h1>تم الدخول بنجاح إلى لوحة التحكم!</h1></div>}
    </>
  );
}