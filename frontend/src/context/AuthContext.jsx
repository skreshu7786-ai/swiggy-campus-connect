import { createContext, useContext, useEffect, useState } from 'react';
import { apiRequest } from '../api/client';

const AuthContext = createContext(null);

export function AuthProvider({ children }) {
  const [user, setUser] = useState(null);
  const [colleges, setColleges] = useState([]);
  const [selectedCollegeId, setSelectedCollegeId] = useState(1);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);

  const loadColleges = async () => {
    try {
      const data = await apiRequest('/campus/colleges');
      setColleges(data);
      if (data.length > 0 && !selectedCollegeId) {
        setSelectedCollegeId(data[0].id);
      }
    } catch {
      // ignore initial offline error
    }
  };

  const loadNotifications = async () => {
    const token = localStorage.getItem('scc_token');
    if (!token) {
      setNotifications([]);
      setUnreadCount(0);
      return;
    }
    try {
      const data = await apiRequest('/auth/notifications');
      setNotifications(data.notifications || []);
      setUnreadCount(data.unread_count || 0);
    } catch {
      // ignore
    }
  };

  const refreshMe = async () => {
    const token = localStorage.getItem('scc_token');
    if (!token) {
      setUser(null);
      setNotifications([]);
      setUnreadCount(0);
      setLoading(false);
      return;
    }
    try {
      const me = await apiRequest('/auth/me');
      setUser(me);
      if (me.college_id) {
        setSelectedCollegeId(me.college_id);
      }
      await loadNotifications();
    } catch {
      localStorage.removeItem('scc_token');
      localStorage.removeItem('scc_refresh_token');
      setUser(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadColleges();
    refreshMe();
  }, []);

  const _persistSession = async (data) => {
    localStorage.setItem('scc_token', data.access_token);
    if (data.refresh_token) {
      localStorage.setItem('scc_refresh_token', data.refresh_token);
    }
    setUser(data.user);
    if (data.user.college_id) {
      setSelectedCollegeId(data.user.college_id);
    }
    await loadNotifications();
    return data.user;
  };

  const login = async (email, password) => {
    const data = await apiRequest('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password }),
    });
    return _persistSession(data);
  };

  const register = async (payload) => {
    const data = await apiRequest('/auth/register', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return _persistSession(data);
  };

  const registerPartner = async (payload) => {
    const data = await apiRequest('/auth/register-partner', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
    return _persistSession(data);
  };

  const logout = async () => {
    const refreshToken = localStorage.getItem('scc_refresh_token');
    try {
      await apiRequest('/auth/logout', {
        method: 'POST',
        body: JSON.stringify({ refresh_token: refreshToken }),
      });
    } catch {
      // ignore network error on logout
    }
    localStorage.removeItem('scc_token');
    localStorage.removeItem('scc_refresh_token');
    setUser(null);
    setNotifications([]);
    setUnreadCount(0);
  };

  const markAllNotificationsRead = async () => {
    try {
      await apiRequest('/auth/notifications/read-all', { method: 'POST' });
      await loadNotifications();
    } catch {
      // ignore
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        setUser,
        colleges,
        loadColleges,
        selectedCollegeId,
        setSelectedCollegeId,
        notifications,
        unreadCount,
        loadNotifications,
        markAllNotificationsRead,
        loading,
        login,
        register,
        registerPartner,
        logout,
        refreshMe,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  return useContext(AuthContext);
}
