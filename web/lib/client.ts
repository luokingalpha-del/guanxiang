/**
 * 匿名浏览器 id（P4 反馈回路）。
 *
 * 它不是账号，也不该被当成账号：一串本地生成的随机串，只用来把同一个人的多次解读
 * 串起来——否则"上次那三条你做到了吗"根本无从关联。换设备、清缓存就断，
 * 这一点写在 UI 的隐私说明里，不假装有账户体系（docs/32）。
 *
 * 为什么要发到服务端：反馈必须落在**某个会话**上，而"同一个人"只有服务端知道
 * （它手里有会话与反馈的关联）。本地历史（`history.ts`）解决的是"翻回上次的盘"，
 * 与这条线互补：一个在本地，一个服务端只记 id 与反馈，不记内容。
 */
const KEY = "guanxiang.client.v1";

function storage(): Storage | null {
  try {
    if (typeof window === "undefined") return null;
    return window.localStorage;
  } catch {
    return null;
  }
}

function randomId(): string {
  // 不用 crypto.randomUUID：老 Safari 与非 HTTPS 下它是 undefined。
  // 这里只需要"够随机、够短、符合 ^[A-Za-z0-9_-]{8,64}$"。
  const alphabet = "abcdefghijklmnopqrstuvwxyz0123456789";
  let out = "";
  for (let i = 0; i < 20; i += 1) {
    out += alphabet[Math.floor(Math.random() * alphabet.length)];
  }
  return out;
}

/** 取（必要时创建）本机匿名 id；隐私模式下拿不到存储就返回 null，调用方据此禁用反馈。 */
export function clientId(): string | null {
  const store = storage();
  if (!store) return null;
  try {
    const existing = store.getItem(KEY);
    if (existing && /^[A-Za-z0-9_-]{8,64}$/.test(existing)) return existing;
    const created = randomId();
    store.setItem(KEY, created);
    return created;
  } catch {
    return null;
  }
}
