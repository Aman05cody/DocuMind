import type {Metadata} from "next";
import {AuthPage} from "@/components/auth-page";
export const metadata:Metadata={title:"Create an account | DocuMind",description:"Create a private DocuMind workspace for your documents.",robots:{index:false,follow:true}};
export default function Signup(){return <AuthPage signup/>}
