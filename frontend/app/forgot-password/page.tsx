import type {Metadata} from "next";
import {SUPPORT_EMAIL} from "@/lib/site-config";
import Link from "next/link";
import {ThemeToggle} from "@/components/theme-toggle";
export const metadata:Metadata={title:"Password recovery | DocuMind",description:"Information about account password recovery.",robots:{index:false}};
export default function ForgotPassword(){return <div className="landing"><main className="public-content"><div className="legal-top"><Link href="/login">← Back to sign in</Link><ThemeToggle/></div><h1>Password recovery</h1><p>Automated password reset is not available yet. DocuMind does not have an email delivery service or verified account-email recovery flow.</p><p>Do not share your password or create another account to recover documents. For questions about the project, contact <a href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>. This address does not provide a verified password-reset or account recovery service.</p><Link href="/demo" className="landing-secondary">Try the demo without signing in</Link></main></div>}
