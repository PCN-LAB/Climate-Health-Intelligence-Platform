/**
 * Persistent, unmissable banner for the Forecast screen ONLY — independent
 * of AppShell's global ModeBanner (real/synthetic demo-mode toggle) and of
 * DataModeContext entirely. Every model this screen serves was fit ONLY on
 * synthetic (distorted) data (see every response's `data_vintage.mode`,
 * always `"synthetic (distorted)"`) — there is no real-data-trained flavor
 * to switch to yet, so this banner is not a toggle, just an honest,
 * always-on fact. It must render the same regardless of what the global
 * mode toggle elsewhere in the app currently shows, so this component takes
 * no props and reads no context.
 */
export default function SyntheticOnlyBanner() {
  return (
    <div
      role="alert"
      className="flex-none rounded-md border border-risk-high/30 bg-risk-high-wash px-4 py-2.5 text-small font-semibold text-risk-high"
    >
      Forecast model: trained on synthetic data only — pending real-data retrain. Every number on
      this screen (including the district/disease rankings below) comes from a model that has never
      seen real surveillance data. This is independent of the app's real/synthetic data-mode toggle
      elsewhere — that toggle does not apply to this screen.
    </div>
  );
}
