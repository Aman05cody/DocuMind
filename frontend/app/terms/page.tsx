import type {Metadata} from "next";
import {SUPPORT_EMAIL} from "@/lib/site-config";
import Link from "next/link";
import {ThemeToggle} from "@/components/theme-toggle";
export const metadata:Metadata={title:"Terms of service | DocuMind",description:"Usage terms for the DocuMind document intelligence project."};
export default function Terms(){return <div className="landing"><main className="public-content legal"><div className="legal-top"><Link href="/">← Back to home</Link><ThemeToggle/></div><h1>Terms of service</h1><p>Last updated 26 December 2026. DocuMind is a student document-intelligence project.</p>
<h2>Use of the service</h2><p>Use only documents you have permission to process. Do not upload malicious, unlawful, confidential or sensitive material. Keep your password private and use a unique password. The service does not currently verify email ownership or support password recovery.</p>
<h2>File and account limits</h2><p>PDF, DOCX, TXT and Markdown files are supported up to 3 MiB each. The hosted workspace currently permits up to 12 documents, 10 MiB of stored original files per account and shared capacity limits; the extraction and indexing limits can reject large or complex documents.</p>
<h2>Answers and availability</h2><p>Retrieval results and optional AI-generated answers may omit context or be inaccurate. Inspect cited passages before relying on results. The service may be briefly unavailable when starting or under resource limits. The demo is restricted to a fictional document and does not require an account.</p>
<h2>Data and contact</h2><p>See the <Link href="/privacy">Privacy policy</Link> for data handling, deletion controls and known limitations. <strong>Contact:</strong> <a href={`mailto:${SUPPORT_EMAIL}`}>{SUPPORT_EMAIL}</a>.</p></main></div>}
