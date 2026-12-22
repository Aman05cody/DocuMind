import "./globals.css";
import type {Metadata} from "next";
export const metadata:Metadata={title:"DocuMind — Document intelligence",description:"Search your documents and inspect the evidence."};
export default function Layout({children}:{children:React.ReactNode}){return <html lang="en"><body>{children}</body></html>}
