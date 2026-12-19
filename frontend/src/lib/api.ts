import { toast } from '@/components/liquid-glass/glass-toast';

export interface FlashMsg {
  category: string;
  message: string;
}

export async function fetchMe(): Promise<{
  authenticated: boolean;
  user_id?: number;
  email?: string;
  flashes?: FlashMsg[];
}> {
  const res = await fetch('/api/v1/me', { credentials: 'include' });
  if (!res.ok) return { authenticated: false };
  return res.json();
}

export async function apiLogin(email: string, password: string): Promise<{ ok: boolean; error?: string }> {
  const res = await fetch('/api/v1/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    credentials: 'include',
    body: JSON.stringify({ email, password }),
  });
  return res.json();
}

export async function apiLogout(): Promise<void> {
  await fetch('/api/v1/logout', { method: 'POST', credentials: 'include' });
}

export async function fetchView<T = Record<string, any>>(
  page: string,
  params?: Record<string, string | number | undefined | null>
): Promise<T & { flashes?: FlashMsg[] }> {
  const qs = new URLSearchParams();
  if (params) {
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v) !== '') {
        qs.set(k, String(v));
      }
    });
  }
  const query = qs.toString();
  const url = `/api/v1/view/${page}${query ? `?${query}` : ''}`;
  let res: Response;
  try {
    res = await fetch(url, { credentials: 'include' });
  } catch {
    toast.error(`Network error while loading ${page}.`);
    throw new Error(`Network error loading ${page}`);
  }
  if (res.status === 401) {
    window.location.replace('/login?next=/');
    throw new Error('UNAUTHORIZED');
  }
  if (!res.ok) {
    toast.error(`Failed to load ${page} (${res.status}).`);
    throw new Error(`Failed to load ${page} (${res.status})`);
  }
  return res.json();
}

/**
 * Submit a form directly to an existing Flask POST route with redirect:'manual'
 * so Flask commits the change and preserves any flash() messages for the next fetchView().
 * A normal Flask 302 redirect surfaces as type='opaqueredirect' (status 0) — treat that as success.
 */
export async function postFlaskForm(
  actionUrl: string,
  fields: Record<string, string | number | boolean | undefined | null>
): Promise<void> {
  const fd = new FormData();
  Object.entries(fields).forEach(([k, v]) => {
    if (v === undefined || v === null) return;
    if (typeof v === 'boolean') {
      if (v) fd.append(k, 'on');
      return;
    }
    fd.append(k, String(v));
  });
  let res: Response;
  try {
    res = await fetch(actionUrl, {
      method: 'POST',
      body: fd,
      credentials: 'include',
      redirect: 'manual',
    });
  } catch {
    toast.error('Network error. Please check your connection and try again.');
    throw new Error('NETWORK_ERROR');
  }
  if (res.status === 401) {
    window.location.replace('/login?next=/');
    throw new Error('UNAUTHORIZED');
  }
  if (res.type !== 'opaqueredirect' && !res.ok) {
    toast.error('Request failed. Please try again.');
    throw new Error(`REQUEST_FAILED_${res.status}`);
  }
}
