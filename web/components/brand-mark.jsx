export default function BrandMark({ size = 22, className = "brand-mark" }) {
    return <svg className={className} width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" focusable="false">
      <rect width="64" height="64" rx="15" fill="#15130e"/>
      <path d="M24 9V45Q24 54 33 54H38" stroke="#ece3cc" strokeWidth="3.5" strokeLinecap="round" fill="none"/>
      <rect x="16.5" y="19" width="15" height="21" rx="2.5" fill="#ece3cc"/>
      <path d="M8 36L24 28L36 32L55 14" stroke="#e0a33a" strokeWidth="5.5" strokeLinecap="round" strokeLinejoin="round" fill="none"/>
    </svg>;
}
