import { useT } from "../i18n";

// The Plustek D600 Plus as it stands on the kiosk desk: a KTP lines up with the ▼ mark, slides into the slot,
// the rollers pull it in. Coordinates follow a 1280 px wide photo of the real device. "reading": card is inside.
export function ScannerArt({ reading }: { reading: boolean }) {
  const t = useT();
  return (
    <svg className={`scanner-art${reading ? " reading" : ""}`} viewBox="0 0 1280 910" aria-hidden="true">
      <defs>
        <linearGradient id="sa-ktp" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#8fc3ea" />
          <stop offset=".6" stopColor="#d6ebf9" />
          <stop offset="1" stopColor="#a9d2ef" />
        </linearGradient>
        <linearGradient id="sa-silver" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#e9eaec" />
          <stop offset=".55" stopColor="#c9cbcf" />
          <stop offset="1" stopColor="#a9acb2" />
        </linearGradient>
        <linearGradient id="sa-body" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#2b2d31" />
          <stop offset="1" stopColor="#121315" />
        </linearGradient>
        <linearGradient id="sa-beam" x1="0" x2="1">
          <stop offset="0" stopColor="#2fd27a" stopOpacity="0" />
          <stop offset=".5" stopColor="#2fd27a" />
          <stop offset="1" stopColor="#2fd27a" stopOpacity="0" />
        </linearGradient>
        <clipPath id="sa-slot">
          <rect x="0" y="414" width="1280" height="600" /> {/* the card vanishes as it passes the slot lip */}
        </clipPath>
      </defs>

      <ellipse cx="640" cy="478" rx="640" ry="22" fill="#000" opacity=".08" />
      <rect x="10" y="30" width="1260" height="440" rx="70" fill="url(#sa-body)" />
      <path d="M150 36 H1065 Q1080 36 1080 52 V424 Q1080 436 1066 436 H150 Q136 436 136 422 V52 Q136 36 150 36Z" fill="url(#sa-silver)" />
      <line x1="262" y1="40" x2="262" y2="430" stroke="#9a9da3" strokeWidth="3" />
      <line x1="968" y1="40" x2="968" y2="430" stroke="#9a9da3" strokeWidth="3" />
      <rect x="296" y="66" width="200" height="46" rx="6" fill="#1a1b1e" />
      <text x="314" y="98" fontWeight="700" fontSize="28" fill="#e5e6e8" fontStyle="italic">plustek</text>
      <text x="420" y="104" fontSize="11" fill="#bbb" fontStyle="italic">D600 Plus</text>
      {/* feed slot and the left alignment mark printed on the device */}
      <rect x="262" y="396" width="704" height="22" rx="4" fill="#1a1b1e" />
      <rect x="262" y="414" width="704" height="34" rx="4" fill="#26282c" />
      <path d="M262 366 h30 l-15 20z" fill="#111" />
      {/* power / scan button with its green LED */}
      <rect x="1094" y="96" width="166" height="236" rx="14" fill="#1b1c1f" />
      <circle className="sa-led" cx="1116" cy="122" r="9" fill="#2fd27a" />
      <rect x="1124" y="140" width="116" height="66" rx="14" fill="#55585e" />
      <path d="M1150 226 l22 0 l-11 18z" fill="#eebd19" transform="rotate(-90 1161 235)" />
      <text x="1178" y="232" fontSize="20" fill="#ddd">Scan</text>
      <text x="1178" y="256" fontSize="20" fill="#ddd">Power</text>

      <g className="sa-guide">
        <line x1="268" y1="392" x2="268" y2="880" stroke="#ffb822" strokeWidth="5" strokeDasharray="14 10" />
        <path className="sa-bob" d="M248 300 h40 l-20 30z" fill="#ffb822" />
        <rect x="300" y="830" rx="18" width="450" height="64" fill="#052240" opacity=".88" />
        <text x="324" y="873" fontWeight="600" fontSize="28" fill="#fff">{t("scan.alignHint")}</text>
      </g>
      <g clipPath="url(#sa-slot)">
        {/* a KTP is 85.6 x 54 mm: 400 x 252 px at this slot's scale, left edge on the ▼ mark */}
        <g className="sa-card">
          <rect x="268" y="416" width="400" height="252" rx="16" fill="url(#sa-ktp)" stroke="#5b8fc2" strokeWidth="2" />
          <rect x="560" y="450" width="86" height="112" rx="8" fill="#02275d" opacity=".25" />
          <rect x="292" y="440" width="70" height="16" rx="4" fill="#02275d" opacity=".55" />
          <rect x="292" y="486" width="220" height="12" rx="4" fill="#fff" opacity=".9" />
          <rect x="292" y="514" width="180" height="12" rx="4" fill="#fff" opacity=".9" />
          <rect x="292" y="542" width="200" height="12" rx="4" fill="#fff" opacity=".9" />
          <rect x="292" y="570" width="150" height="12" rx="4" fill="#fff" opacity=".9" />
        </g>
      </g>
      <rect className="sa-beam" x="262" y="404" width="700" height="10" rx="5" fill="url(#sa-beam)" />
      <g className="sa-done">
        <circle cx="1180" cy="470" r="46" fill="#1a7f4e" />
        <path d="M1158 470 l15 15 l30 -32" stroke="#fff" strokeWidth="10" fill="none" strokeLinecap="round" strokeLinejoin="round" />
      </g>
    </svg>
  );
}
