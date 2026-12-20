import type { Metadata } from 'next';
import './globals.css';
export const metadata: Metadata = {title:'EvalForge — Evaluation workspace',description:'Measure, compare and improve AI systems before deployment.'};
export default function Layout({children}:{children:React.ReactNode}){return <html lang="en"><body>{children}</body></html>}