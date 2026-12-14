import React, { useState, useEffect } from 'react';
import { useNavigate, useLocation } from 'react-router-dom';
import { LogIn, KeyRound } from 'lucide-react';
import { useAuth } from '../contexts/AuthContext';
import { api, API_BASE } from '../services/api';
import logo from '../kure_monitor_logo.svg';

const Login = () => {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [ssoConfig, setSsoConfig] = useState({ enabled: false });
  const { login, isAuthenticated, setupRequired } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  // Read theme from localStorage (same key as Dashboard)
  const [isDark] = useState(() => {
    if (typeof window !== 'undefined') {
      return localStorage.getItem('kure-theme') === 'dark';
    }
    return false;
  });

  useEffect(() => {
    if (isDark) {
      document.documentElement.classList.add('dark');
    } else {
      document.documentElement.classList.remove('dark');
    }
  }, [isDark]);

  // Check SSO config on mount and URL errors
  useEffect(() => {
    api.getSSOConfig()
      .then((cfg) => {
        if (cfg) setSsoConfig(cfg);
      })
      .catch(() => {
        // Ignore failure, fallback to username/password
      });

    const params = new URLSearchParams(location.search);
    const ssoError = params.get('sso_error');
    if (ssoError) {
      setError(decodeURIComponent(ssoError));
    }
  }, [location.search]);

  // Redirect if already authenticated, or if setup is required
  useEffect(() => {
    if (setupRequired) {
      navigate('/setup', { replace: true });
    } else if (isAuthenticated) {
      navigate('/', { replace: true });
    }
  }, [isAuthenticated, setupRequired, navigate]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!username.trim() || !password) return;

    setLoading(true);
    setError('');
    try {
      await login({ username: username.trim(), password });
      navigate('/', { replace: true });
    } catch (err) {
      if (err?.status === 429) {
        setError('Too many attempts — try again soon.');
      } else if (err?.status === 401) {
        setError('Invalid credentials');
      } else {
        setError(err?.message || 'Login failed');
      }
    } finally {
      setLoading(false);
    }
  };

  const handleSSOLogin = () => {
    window.location.href = `${API_BASE}/api/auth/sso/login`;
  };

  return (
    <div className={`min-h-screen flex items-center justify-center ${isDark ? 'bg-gray-900' : 'bg-gray-100'}`}>
      <div className={`w-full max-w-md p-8 rounded-sm shadow-lg ${isDark ? 'bg-gray-800' : 'bg-white'}`}>
        <div className="flex flex-col items-center mb-8">
          <img src={logo} alt="Kure Monitor Logo" className={`h-40 w-auto object-contain mb-3 ${isDark ? 'bg-white p-2 rounded-sm' : ''}`} />
          <h1 className={`text-2xl font-bold ${isDark ? 'text-gray-100' : 'text-gray-900'}`}>
            Kure Monitor
          </h1>
          <p className={`mt-2 text-sm ${isDark ? 'text-gray-400' : 'text-gray-600'}`}>
            Sign in to access the dashboard
          </p>
        </div>

        <form onSubmit={handleSubmit} className="space-y-6">
          <div>
            <label
              htmlFor="username"
              className={`block text-sm font-medium mb-2 ${isDark ? 'text-gray-300' : 'text-gray-700'}`}
            >
              Username or Email
            </label>
            <input
              id="username"
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Enter your username or email"
              autoComplete="username"
              autoFocus
              className={`w-full px-4 py-3 rounded-sm border text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 ${
                isDark
                  ? 'bg-gray-700 border-gray-600 text-gray-200 placeholder-gray-500'
                  : 'bg-white border-gray-300 text-gray-900 placeholder-gray-400'
              }`}
            />
          </div>

          <div>
            <label
              htmlFor="password"
              className={`block text-sm font-medium mb-2 ${isDark ? 'text-gray-300' : 'text-gray-700'}`}
            >
              Password
            </label>
            <input
              id="password"
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              placeholder="Enter your password"
              autoComplete="current-password"
              className={`w-full px-4 py-3 rounded-sm border text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 ${
                isDark
                  ? 'bg-gray-700 border-gray-600 text-gray-200 placeholder-gray-500'
                  : 'bg-white border-gray-300 text-gray-900 placeholder-gray-400'
              }`}
            />
          </div>

          {error && (
            <div
              role="alert"
              className={`text-sm p-3 rounded-sm ${isDark ? 'bg-red-900/50 text-red-300' : 'bg-red-50 text-red-700'}`}
            >
              {error}
            </div>
          )}

          <button
            type="submit"
            disabled={loading || !username.trim() || !password}
            className={`w-full flex items-center justify-center space-x-2 px-4 py-3 rounded-sm text-sm font-medium text-white transition-colors ${
              loading || !username.trim() || !password
                ? 'bg-blue-400 cursor-not-allowed'
                : 'bg-blue-600 hover:bg-blue-700'
            }`}
          >
            {loading ? (
              <div className="w-5 h-5 border-2 border-white border-t-transparent rounded animate-spin" />
            ) : (
              <>
                <LogIn className="w-4 h-4" />
                <span>Sign In</span>
              </>
            )}
          </button>
        </form>

        {ssoConfig?.enabled && (
          <div className="mt-6">
            <div className="relative">
              <div className="absolute inset-0 flex items-center">
                <div className={`w-full border-t ${isDark ? 'border-gray-700' : 'border-gray-200'}`} />
              </div>
              <div className="relative flex justify-center text-xs uppercase">
                <span className={`px-2 ${isDark ? 'bg-gray-800 text-gray-400' : 'bg-white text-gray-500'}`}>
                  Or continue with
                </span>
              </div>
            </div>

            <button
              type="button"
              onClick={handleSSOLogin}
              className={`w-full mt-4 flex items-center justify-center space-x-2 px-4 py-3 rounded-sm text-sm font-medium border transition-colors ${
                isDark
                  ? 'bg-gray-700 hover:bg-gray-600 border-gray-600 text-gray-100'
                  : 'bg-white hover:bg-gray-50 border-gray-300 text-gray-800 shadow-xs'
              }`}
            >
              <KeyRound className="w-4 h-4 text-blue-500" />
              <span>Sign in with Keycloak (SSO)</span>
            </button>
          </div>
        )}
      </div>
    </div>
  );
};

export default Login;
