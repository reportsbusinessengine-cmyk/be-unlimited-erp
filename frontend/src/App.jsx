import React from "react";
import api from "./api"; // تأكد أن baseURL في ملف api.js هو '/api/v1'

const styles = `
@import url('https://fonts.googleapis.com/css2?family=Cairo:wght@300;400;600;700;900&display=swap');
.container { font-family: 'Cairo', sans-serif; direction: rtl; background: #060e1c; min-height: 100vh; padding: 40px; color: #ddeeff; text-align: center; }
.grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 20px; margin-top: 50px; max-width: 1000px; margin-left: auto; margin-right: auto; }
.card { background: rgba(11,23,39,0.94); border: 2px solid rgba(26,107,255,0.22); padding: 30px; cursor: pointer; transition: 0.3s; border-radius: 16px; }
.card:hover { border-color: #1a6bff; transform: translateY(-10px); background: rgba(26, 107, 255, 0.05); }
.logo-icon { font-size: 50px; margin-bottom: 15px; }
`;

const COMPANIES = [
  { id: "nile", name: "مجموعة النيل للتوزيع", logo: "🏢" },
  { id: "nour", name: "مستشفى النور الطبية", logo: "🏥" },
  { id: "build", name: "شركة المقاولات الحديثة", logo: "🏗️" },
  { id: "factory", name: "مصنع الإنتاج الشامل", logo: "🏭" }
];

export default function App() {
  
  const handleSelect = async (company) => {
    try {
      // بما أن baseURL في api.js هو /api/v1، فإن هذا الطلب يوجه إلى:
      // /api/v1/auth/select-company
      const response = await api.post('/auth/select-company', { 
        company_id: company.id 
      });

      if (response.status === 200) {
        alert(`تم اختيار ${company.name} بنجاح!`);
        console.log("استجابة السيرفر:", response.data);
      }
    } catch (error) {
      // عرض تفصيلي للخطأ من السيرفر
      const errorMsg = error.response?.data?.detail || error.message;
      console.error("خطأ في الاتصال:", errorMsg);
      alert(`تعذر الاتصال بالخادم: ${errorMsg}`);
    }
  };

  return (
    <div className="container">
      <style>{styles}</style>
      <h1>اختر الشركة للبدء</h1>
      <p style={{color: '#6a8fb5'}}>نظام BE Unlimited ERP</p>
      
      <div className="grid">
        {COMPANIES.map((company) => (
          <div key={company.id} className="card" onClick={() => handleSelect(company)}>
            <div className="logo-icon">{company.logo}</div>
            <h3>{company.name}</h3>
          </div>
        ))}
      </div>
    </div>
  );
}