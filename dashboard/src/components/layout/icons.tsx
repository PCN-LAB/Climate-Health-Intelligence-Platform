// Small inline line icons — currentColor so they inherit theme tokens with
// no extra asset requests. Ported (as markup, not files) from the
// reference's chip-shell.js icon() helper.
import type { SVGProps } from 'react';

function Icon({ children, ...rest }: SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.8}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      {...rest}
    >
      {children}
    </svg>
  );
}

export function DashboardIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <rect x="3" y="3" width="7" height="7" rx="1.5" />
      <rect x="14" y="3" width="7" height="7" rx="1.5" />
      <rect x="3" y="14" width="7" height="7" rx="1.5" />
      <rect x="14" y="14" width="7" height="7" rx="1.5" />
    </Icon>
  );
}

export function TrendsIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M3 17l5-5 4 3 6-7" />
      <path d="M14 8h4v4" />
    </Icon>
  );
}

export function ForecastIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M3 12h4l3 7 4-16 3 9h4" />
    </Icon>
  );
}

export function GraphIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <circle cx="6" cy="7" r="2.5" />
      <circle cx="18" cy="6" r="2.5" />
      <circle cx="12" cy="17" r="2.5" />
      <path d="M8.2 8.4l2.5 6.4M16.4 8.2L13.4 15" />
    </Icon>
  );
}

export function NlpIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M4 5h16v10H8l-4 4z" />
      <path d="M8 9h8M8 12h5" />
    </Icon>
  );
}

export function PipelineIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <rect x="3" y="4" width="18" height="5" rx="1.5" />
      <rect x="3" y="15" width="18" height="5" rx="1.5" />
      <path d="M8 9v6M16 9v6" />
    </Icon>
  );
}

export function LogoMark(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M3 14h4l3-8 4 14 3-6h4" />
    </Icon>
  );
}

export function CalendarIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <rect x="3" y="5" width="18" height="16" rx="2" />
      <path d="M3 10h18M8 3v4M16 3v4" />
    </Icon>
  );
}

export function ChevronDownIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <Icon {...props}>
      <path d="M6 9l6 6 6-6" />
    </Icon>
  );
}

export const NAV_ICONS: Record<string, (props: SVGProps<SVGSVGElement>) => JSX.Element> = {
  dashboard: DashboardIcon,
  trends: TrendsIcon,
  forecast: ForecastIcon,
  graph: GraphIcon,
  nlp: NlpIcon,
  pipeline: PipelineIcon,
};
