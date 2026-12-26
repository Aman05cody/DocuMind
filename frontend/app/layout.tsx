import "./globals.css";
import type {Metadata} from "next";
import {themeBootScript} from "@/lib/theme.mjs";
export const metadata:Metadata={
  metadataBase:new URL("https://documind-app-v2.vercel.app"),
  title:"DocuMind — Document intelligence",
  description:"Search your documents, inspect cited evidence, and ask grounded questions.",
  openGraph:{title:"DocuMind — Document intelligence",description:"Search your documents and inspect cited evidence. Try the fictional sample without an account.",url:"https://documind-app-v2.vercel.app/",siteName:"DocuMind",type:"website"},
};
export default function Layout({children}:{children:React.ReactNode}){
  return <html lang="en" suppressHydrationWarning><head><script dangerouslySetInnerHTML={{__html:themeBootScript}}/></head><body>{children}</body></html>
}
