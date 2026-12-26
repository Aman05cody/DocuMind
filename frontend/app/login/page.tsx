import type {Metadata} from "next";
import {AuthPage} from "@/components/auth-page";
export const metadata:Metadata={title:"Sign in | DocuMind",description:"Sign in to your private document library.",robots:{index:false,follow:true}};
export default function Login(){return <AuthPage/>}
