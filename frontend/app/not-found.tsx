import Link from "next/link";
import {NotFoundTitle} from "@/components/not-found-title";
import {Layers} from "lucide-react";
export default function NotFound(){return <main className="landing not-found"><NotFoundTitle/><span className="logo"><Layers size={24}/></span><div className="section-kicker">404 · PAGE NOT FOUND</div><h1>This page isn't here.</h1><p>Return to DocuMind or explore the guest demo.</p><div className="landing-buttons"><Link className="landing-primary" href="/">Back to home</Link><Link className="landing-secondary" href="/demo">Try the demo</Link></div></main>}
