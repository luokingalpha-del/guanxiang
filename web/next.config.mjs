/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // 开发时用 http://127.0.0.1:3000 打开（dev server 自己报的是 localhost）。
  // 不声明的话 Next 会在控制台/开发浮层里报 "Cross origin request detected"——
  // 那一条会变成左下角那个「1 Issue」徽标。它只在 dev 出现，不影响生产构建。
  allowedDevOrigins: ["127.0.0.1"],
};

export default nextConfig;
