import type {Metadata} from "next";
import Link from "next/link";
import {Layers} from "lucide-react";
import {ThemeToggle} from "@/components/theme-toggle";
import {DemoWorkspace} from "@/components/demo-workspace";
export const metadata: Metadata = {title:"Try the demo | DocuMind",description:"Explore a fictional document, retrieve passages and inspect source citations without signing up."};
export default function DemoPage(){return <div className="landing"><nav className="landing-nav"><Link href="/" className="landing-brand"><span className="logo"><Layers size={22}/></span>DocuMind</Link><div className="landing-actions"><ThemeToggle/><Link href="/login">Sign in</Link></div></nav><main className="public-content"><div className="section-kicker">NO ACCOUNT REQUIRED</div><h1>Try DocuMind</h1><p>Explore a harmless fictional project brief. Search or ask questions, then open the cited evidence.</p><DemoWorkspace/></main></div>}
