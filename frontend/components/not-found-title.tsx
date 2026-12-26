"use client";
import {useEffect} from "react";
export function NotFoundTitle(){useEffect(()=>{const prior=document.title;document.title="Page not found — DocuMind";return()=>{document.title=prior}},[]);return null}
