"""Shared site footer markup for SmartSignalHub frontend pages."""

from datetime import datetime, timezone


def render_site_footer(legal_prefix: str = "../../../public_site/legal") -> str:
    year = datetime.now(tz=timezone.utc).year
    return f"""
    <footer class="site-footer" aria-label="Site footer">
      <div class="site-footer-inner">
        <div class="footer-socials">
          <a class="social-facebook" href="https://www.facebook.com/BitcoinLiveSignalsOfficial" target="_blank" rel="noopener noreferrer" aria-label="Facebook">Facebook</a>
          <a class="social-linkedin" href="https://www.linkedin.com/in/sandro-abashishvili/" target="_blank" rel="noopener noreferrer" aria-label="LinkedIn">LinkedIn</a>
          <a class="social-x" href="https://x.com/BTC_LiveSignals" target="_blank" rel="noopener noreferrer" aria-label="X">X</a>
          <a class="social-github" href="https://github.com/sandroabashishvili" target="_blank" rel="noopener noreferrer" aria-label="GitHub">GitHub</a>
          <a class="social-portfolio" href="https://sandro-abashishvili.de/" target="_blank" rel="noopener noreferrer" aria-label="Portfolio">Portfolio</a>
          <a class="social-telegram" href="https://t.me/bitcoin_live_signals_bot" target="_blank" rel="noopener noreferrer" aria-label="Telegram">Telegram</a>
          <a class="social-youtube" href="https://www.youtube.com/@BitcoinLiveSignalsOfficial" target="_blank" rel="noopener noreferrer" aria-label="YouTube">YouTube</a>
        </div>
        <p class="footer-copy"><span class="footer-copy-brand">© {year} Bitcoin Live Signals</span><span class="footer-copy-sep"> • </span><span class="footer-copy-note">Educational use only. Not financial advice.</span></p>
        <nav class="footer-legal" aria-label="Legal links">
          <a href="{legal_prefix}/impressum.html">Impressum</a>
          <a href="{legal_prefix}/datenschutz.html">Datenschutz</a>
        </nav>
      </div>
    </footer>
"""
