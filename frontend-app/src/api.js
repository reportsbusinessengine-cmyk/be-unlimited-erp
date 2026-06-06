import axios from 'axios';

const api = axios.create({
  baseURL: 'http://127.0.0.1:8000', // رابط الـ Backend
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

export default api;