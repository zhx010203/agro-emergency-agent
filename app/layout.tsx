import type { Metadata } from "next";
import "./globals.css";
import "./extras.css";
import "./map.css";
import "./algorithm.css";
import "./service.css";

export const metadata: Metadata = {
  title: "农灾遥感应急智能体",
  description: "多源遥感数据智能解译、灾情统计与应急报告自动生成平台",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return <html lang="zh-CN"><body>{children}</body></html>;
}
