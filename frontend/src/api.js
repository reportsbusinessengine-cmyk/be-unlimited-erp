import axios from 'axios';

// إعداد الاتصال بالسيرفر
// تم تغيير الـ baseURL ليكون مساراً نسبياً، وسيقوم الـ Proxy بتحويله
const api = axios.create({
  baseURL: '/api/v1', 
  headers: {
    'Content-Type': 'application/json',
  },
});

// هذا "المعترض" سيضيف الـ Token تلقائياً لكل طلب
api.interceptors.request.use((config) => {
  const token = localStorage.getItem('access_token');
  if (token) {
    config.headers.Authorization = `Bearer ${token}`;
  }
  return config;
}, (error) => {
  return Promise.reject(error);
});

// معالجة الردود: إذا انتهت صلاحية التوكن (401)، نقوم بتسجيل الخروج تلقائياً
api.interceptors.response.use(
  (response) => response,
  (error) => {
    if (error.response?.status === 401) {
      localStorage.removeItem('access_token');
      // إعادة تحميل الصفحة للعودة لشاشة البداية
      window.location.reload(); 
    }
    return Promise.reject(error);
  }
);

export default api;