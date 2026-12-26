import type {MetadataRoute} from "next";
export default function sitemap():MetadataRoute.Sitemap{return ["/","/demo","/privacy","/terms"].map(path=>({url:"https://documind-app-v2.vercel.app"+path}))}
