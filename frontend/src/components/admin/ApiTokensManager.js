import React, { useState, useEffect, useCallback } from 'react';
import { KeyRound, Plus, Trash2, Copy, Check, AlertTriangle } from 'lucide-react';
import { API_BASE } from '../../services/api';

const ApiTokensManager = ({ isDark = false, onError, onSuccess }) => {
  const [tokens, setTokens] = useState([]);
  const [loading, setLoading] = useState(true);
  const [creating, setCreating] = useState(false);

  // Create form state
  const [name, setName] = useState('');
  const [permission, setPermission] = useState('read');
  const [noExpiration, setNoExpiration] = useState(false);
  const [expiresAt, setExpiresAt] = useState('');

  // Newly created token (shown once)
  const [createdToken, setCreatedToken] = useState(null);
  const [copied, setCopied] = useState(false);

  const fetchTokens = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/admin/tokens`, { credentials: 'include' });
      if (!res.ok) throw new Error('Failed to load API tokens');
      const data = await res.json();
      setTokens(Array.isArray(data) ? data : []);
    } catch (err) {
      onError?.(err.message || 'Failed to load API tokens');
    } finally {
      setLoading(false);
    }
  }, [onError]);

  useEffect(() => {
    fetchTokens();
  }, [fetchTokens]);

  const handleCreate = async (e) => {
    e.preventDefault();
    if (!name.trim()) {
      onError?.('Token name is required.');
      return;
    }
    if (!noExpiration && !expiresAt) {
      onError?.('Please select an expiration date or enable "No expiration".');
      return;
    }

    setCreating(true);
    try {
      const res = await fetch(`${API_BASE}/api/admin/tokens`, {
        method: 'POST',
        credentials: 'include',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          name: name.trim(),
          permission,
          expires_at: noExpiration ? null : expiresAt,
        }),
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || 'Failed to create API token');
      }
      setCreatedToken(data);
      setCopied(false);
      setName('');
      setExpiresAt('');
      setNoExpiration(false);
      onSuccess?.(`API token "${data.name}" created.`);
      await fetchTokens();
    } catch (err) {
      onError?.(err.message || 'Failed to create API token');
    } finally {
      setCreating(false);
    }
  };

  const handleRevoke = async (token) => {
    if (!window.confirm(`Revoke API token "${token.name}"? Any integration using it will immediately lose access.`)) {
      return;
    }
    try {
      const res = await fetch(`${API_BASE}/api/admin/tokens/${token.id}`, {
        method: 'DELETE',
        credentials: 'include',
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw new Error(data.detail || 'Failed to revoke token');
      }
      if (createdToken?.id === token.id) {
        setCreatedToken(null);
      }
      onSuccess?.(`API token "${token.name}" revoked.`);
      await fetchTokens();
    } catch (err) {
      onError?.(err.message || 'Failed to revoke token');
    }
  };

  const handleCopy = async () => {
    if (!createdToken?.token) return;
    try {
      await navigator.clipboard.writeText(createdToken.token);
      setCopied(true);
      setTimeout(() => setCopied(false), 2500);
    } catch {
      onError?.('Could not copy to clipboard — please select and copy manually.');
    }
  };

  const formatDate = (iso) => {
    if (!iso) return 'Never';
    try {
      return new Date(iso).toLocaleDateString();
    } catch {
      return iso;
    }
  };

  const cardCls = `rounded-sm border p-5 ${isDark ? 'bg-gray-800/60 border-gray-700' : 'bg-white border-gray-200'}`;
  const inputCls = `w-full px-3 py-2 rounded-sm border text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 ${
    isDark
      ? 'bg-gray-700 border-gray-600 text-gray-100 placeholder-gray-400'
      : 'bg-white border-gray-300 text-gray-900 placeholder-gray-400'
  }`;
  const labelCls = `block text-xs font-medium mb-1 ${isDark ? 'text-gray-300' : 'text-gray-700'}`;

  // Minimum date for expiration date picker (tomorrow)
  const tomorrow = new Date(Date.now() + 86400000).toISOString().split('T')[0];

  return (
    <div className="space-y-6">
      <div>
        <h3 className={`text-lg font-semibold flex items-center gap-2 ${isDark ? 'text-gray-100' : 'text-gray-900'}`}>
          <KeyRound className="w-5 h-5 text-blue-500" />
          API Access Tokens
        </h3>
        <p className={`text-sm mt-1 ${isDark ? 'text-gray-400' : 'text-gray-600'}`}>
          Create scoped access tokens for external integrations (CI/CD, monitoring, scripts). Pass tokens via{' '}
          <code className="px-1 py-0.5 rounded bg-gray-200 dark:bg-gray-700 text-xs">Authorization: Bearer &lt;token&gt;</code>.
        </p>
      </div>

      {/* One-time reveal banner */}
      {createdToken && (
        <div className={`rounded-sm border p-4 ${isDark ? 'bg-amber-900/30 border-amber-700' : 'bg-amber-50 border-amber-300'}`}>
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="w-5 h-5 text-amber-500 flex-shrink-0 mt-0.5" />
            <div className="flex-1 min-w-0">
              <p className={`text-sm font-semibold ${isDark ? 'text-amber-200' : 'text-amber-900'}`}>
                Copy your new API token now — you won&apos;t be able to see it again!
              </p>
              <div className="mt-2 flex items-center gap-2">
                <code
                  className={`flex-1 px-3 py-2 rounded-sm text-xs font-mono break-all border ${
                    isDark ? 'bg-gray-900 border-gray-700 text-green-300' : 'bg-white border-amber-200 text-gray-900'
                  }`}
                >
                  {createdToken.token}
                </code>
                <button
                  type="button"
                  onClick={handleCopy}
                  className="inline-flex items-center gap-1.5 px-3 py-2 rounded-sm text-xs font-medium bg-blue-600 hover:bg-blue-700 text-white"
                >
                  {copied ? <Check className="w-4 h-4" /> : <Copy className="w-4 h-4" />}
                  {copied ? 'Copied' : 'Copy'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Create Token Form */}
      <form onSubmit={handleCreate} className={cardCls}>
        <h4 className={`text-sm font-semibold mb-4 ${isDark ? 'text-gray-200' : 'text-gray-800'}`}>
          Add New Token
        </h4>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          <div>
            <label htmlFor="token-name" className={labelCls}>Token Name</label>
            <input
              id="token-name"
              type="text"
              required
              placeholder="e.g. GitLab CI, PagerDuty"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className={inputCls}
            />
          </div>

          <div>
            <label htmlFor="token-permission" className={labelCls}>Permission</label>
            <select
              id="token-permission"
              value={permission}
              onChange={(e) => setPermission(e.target.value)}
              className={inputCls}
            >
              <option value="read">Read (read-only API access)</option>
              <option value="write">Write (read &amp; write API access)</option>
            </select>
          </div>

          <div>
            <label htmlFor="token-expires" className={labelCls}>Expiration Date</label>
            <input
              id="token-expires"
              type="date"
              min={tomorrow}
              disabled={noExpiration}
              required={!noExpiration}
              value={noExpiration ? '' : expiresAt}
              onChange={(e) => setExpiresAt(e.target.value)}
              className={`${inputCls} ${noExpiration ? 'opacity-50 cursor-not-allowed' : ''}`}
            />
            <label className={`inline-flex items-center gap-2 mt-2 text-xs cursor-pointer ${isDark ? 'text-gray-300' : 'text-gray-600'}`}>
              <input
                type="checkbox"
                checked={noExpiration}
                onChange={(e) => setNoExpiration(e.target.checked)}
                className="rounded border-gray-300 text-blue-600 focus:ring-blue-500"
              />
              No expiration (never expires)
            </label>
          </div>
        </div>

        <div className="mt-4 flex justify-end">
          <button
            type="submit"
            disabled={creating}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-sm text-sm font-medium text-white bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 transition-colors"
          >
            <Plus className="w-4 h-4" />
            {creating ? 'Creating...' : 'Create Token'}
          </button>
        </div>
      </form>

      {/* Active Tokens Table */}
      <div className={cardCls}>
        <h4 className={`text-sm font-semibold mb-3 ${isDark ? 'text-gray-200' : 'text-gray-800'}`}>
          Active Tokens ({tokens.length})
        </h4>
        {loading ? (
          <p className={`text-sm ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>Loading tokens...</p>
        ) : tokens.length === 0 ? (
          <p className={`text-sm ${isDark ? 'text-gray-400' : 'text-gray-500'}`}>
            No active API tokens yet. Create one above to integrate external applications.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm text-left">
              <thead>
                <tr className={`border-b text-xs uppercase ${isDark ? 'border-gray-700 text-gray-400' : 'border-gray-200 text-gray-500'}`}>
                  <th className="py-2 pr-4">Name</th>
                  <th className="py-2 pr-4">Prefix</th>
                  <th className="py-2 pr-4">Permission</th>
                  <th className="py-2 pr-4">Expires</th>
                  <th className="py-2 pr-4">Last Used</th>
                  <th className="py-2 text-right">Actions</th>
                </tr>
              </thead>
              <tbody className={`divide-y ${isDark ? 'divide-gray-700' : 'divide-gray-200'}`}>
                {tokens.map((t) => (
                  <tr key={t.id}>
                    <td className={`py-2.5 pr-4 font-medium ${isDark ? 'text-gray-100' : 'text-gray-900'}`}>
                      {t.name}
                    </td>
                    <td className="py-2.5 pr-4 font-mono text-xs text-gray-500 dark:text-gray-400">
                      {t.key_prefix ? `${t.key_prefix}...` : '—'}
                    </td>
                    <td className="py-2.5 pr-4">
                      <span
                        className={`inline-flex px-2 py-0.5 rounded text-xs font-medium ${
                          t.permission === 'write'
                            ? isDark
                              ? 'bg-amber-900/50 text-amber-300'
                              : 'bg-amber-100 text-amber-800'
                            : isDark
                              ? 'bg-blue-900/50 text-blue-300'
                              : 'bg-blue-100 text-blue-800'
                        }`}
                      >
                        {t.permission}
                      </span>
                    </td>
                    <td className="py-2.5 pr-4 text-xs">
                      {t.is_expired ? (
                        <span className="px-2 py-0.5 rounded bg-red-100 dark:bg-red-900/50 text-red-700 dark:text-red-300 font-medium">
                          Expired ({formatDate(t.expires_at)})
                        </span>
                      ) : (
                        <span className={isDark ? 'text-gray-300' : 'text-gray-700'}>
                          {formatDate(t.expires_at)}
                        </span>
                      )}
                    </td>
                    <td className="py-2.5 pr-4 text-xs text-gray-500 dark:text-gray-400">
                      {t.last_used_at ? formatDate(t.last_used_at) : 'Never'}
                    </td>
                    <td className="py-2.5 text-right">
                      <button
                        type="button"
                        onClick={() => handleRevoke(t)}
                        className="inline-flex items-center gap-1 px-2.5 py-1 rounded-sm text-xs font-medium text-red-600 hover:bg-red-50 dark:text-red-400 dark:hover:bg-red-900/30"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                        Revoke
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};

export default ApiTokensManager;
