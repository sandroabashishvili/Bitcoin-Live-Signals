"""Shared runtime clock and countdown helpers for frontend pages."""


def render_runtime_clock_strip() -> str:
    return """
          <div class="runtime-clock-strip" aria-label="Runtime clock">
            <span class="runtime-clock-item runtime-clock-item-live">
              <span class="runtime-clock-label"><span class="live-dot" aria-hidden="true"></span>System Clock</span>
              <strong class="runtime-clock-value" data-system-time>--:--:--</strong>
            </span>
            <span class="runtime-clock-item runtime-clock-item-countdown">
              <span class="runtime-clock-label">Next Signal Incoming</span>
              <strong class="runtime-clock-value" data-next-signal-countdown>--:--</strong>
              <span class="countdown-track" aria-hidden="true"><span class="countdown-fill" data-next-signal-bar></span></span>
            </span>
          </div>
"""


def render_runtime_clock_script() -> str:
    return """
    <script>
      (() => {
        const systemTimeNode = document.querySelector('[data-system-time]');
        const countdownNode = document.querySelector('[data-next-signal-countdown]');
        const countdownBar = document.querySelector('[data-next-signal-bar]');
        if (!systemTimeNode || !countdownNode) {
          return;
        }

        const systemFormatter = new Intl.DateTimeFormat('en-GB', {
          timeZone: 'UTC',
          hour: '2-digit',
          minute: '2-digit',
          second: '2-digit',
          hour12: false,
        });

        const update = () => {
          const now = new Date();
          systemTimeNode.textContent = `${systemFormatter.format(now)} UTC`;

          const nextCloseMs = Math.ceil(now.getTime() / 900000) * 900000;
          const remainingMs = Math.max(0, nextCloseMs - now.getTime());
          const totalSeconds = Math.floor(remainingMs / 1000);
          const minutes = String(Math.floor(totalSeconds / 60)).padStart(2, '0');
          const seconds = String(totalSeconds % 60).padStart(2, '0');
          countdownNode.textContent = `${minutes}:${seconds}`;
          const isSafe = totalSeconds > 300;
          countdownNode.classList.toggle('countdown-safe', isSafe);
          countdownNode.classList.toggle('countdown-urgent', !isSafe);
          if (countdownBar) {
            const pct = Math.min(100, Math.max(2, ((900 - totalSeconds) / 900) * 100));
            countdownBar.style.width = `${pct.toFixed(1)}%`;
            countdownBar.classList.toggle('countdown-safe', isSafe);
            countdownBar.classList.toggle('countdown-urgent', !isSafe);
          }
        };

        update();
        window.setInterval(update, 1000);
      })();
    </script>
    <script>
      (() => {
        const controls = Array.from(document.querySelectorAll(".hero-control"));
        if (!controls.length) return;
        controls.forEach((control) => {
          control.addEventListener("touchstart", (event) => {
            const summary = control.querySelector("summary");
            if (!summary || !summary.contains(event.target)) return;
            event.preventDefault();
            controls.forEach((other) => {
              if (other !== control) other.open = false;
            });
            control.open = !control.open;
          });
        });
        controls.forEach((control) => {
          control.addEventListener("toggle", () => {
            if (!control.open) return;
            controls.forEach((other) => {
              if (other !== control) other.open = false;
            });
          });
        });

        const canHover = window.matchMedia("(hover: hover) and (pointer: fine)").matches;
        if (!canHover) return;
        controls.forEach((control) => {
          let closeTimer = null;
          const scheduleClose = () => {
            if (closeTimer) window.clearTimeout(closeTimer);
            closeTimer = window.setTimeout(() => {
              control.open = false;
            }, 180);
          };
          const cancelClose = () => {
            if (closeTimer) window.clearTimeout(closeTimer);
            closeTimer = null;
          };
          control.addEventListener("mouseenter", () => {
            cancelClose();
            controls.forEach((other) => {
              if (other !== control) other.open = false;
            });
            control.open = true;
          });
          control.addEventListener("mouseleave", scheduleClose);
          control.addEventListener("focusout", scheduleClose);
          const menu = control.querySelector(".hero-control-menu");
          if (menu) {
            menu.addEventListener("mouseenter", cancelClose);
            menu.addEventListener("mouseleave", scheduleClose);
          }
        });

        document.addEventListener("click", (event) => {
          if (controls.some((control) => control.contains(event.target))) return;
          controls.forEach((control) => {
            control.open = false;
          });
        });
      })();
    </script>
    <script>
      (() => {
        // Chart pages have their own in-place JS auto-refresh (preserves zoom/drawings).
        if (document.getElementById("chart-container")) return;

        let lastStamp = "";
        let lastBucket = Math.floor((Date.now() - 90000) / 900000);
        let checking = false;

        const currentBucket = () => Math.floor((Date.now() - 90000) / 900000);

        const msUntilNextWindow = () => {
          const now = new Date();
          const m = now.getUTCMinutes();
          const s = now.getUTCSeconds();
          const targets = [1, 16, 31, 46];
          const nextMin = targets.find((t) => t > m || (t === m && s < 30));
          const deltaMin = nextMin !== undefined ? nextMin - m : (60 - m) + 1;
          return Math.max(10000, (deltaMin * 60 - s + 30) * 1000);
        };

        const fetchStamp = async () => {
          try {
            const url = new URL(window.location.href);
            url.searchParams.set("_t", String(Date.now()));
            const res = await fetch(url.toString(), { method: "HEAD", cache: "no-store" });
            if (!res.ok) return "";
            return `${res.headers.get("etag") || ""}|${res.headers.get("last-modified") || ""}|${res.headers.get("content-length") || ""}`;
          } catch {
            return "";
          }
        };

        const checkAndReload = async (retriesLeft = 8) => {
          if (checking) return;
          if (document.visibilityState !== "visible") {
            scheduleNext();
            return;
          }
          checking = true;
          try {
            const stamp = await fetchStamp();
            if (stamp && lastStamp && stamp !== lastStamp) {
              window.location.reload();
              return;
            }
            if (stamp && !lastStamp) lastStamp = stamp;
          } finally {
            checking = false;
          }
          if (retriesLeft <= 1) {
            lastBucket = currentBucket();
            scheduleNext();
            return;
          }
          window.setTimeout(() => checkAndReload(retriesLeft - 1), 30000);
        };

        const scheduleNext = () => {
          window.setTimeout(() => checkAndReload(8), msUntilNextWindow());
        };

        fetchStamp().then((s) => { if (s) lastStamp = s; });
        scheduleNext();
        document.addEventListener("visibilitychange", () => {
          if (document.visibilityState === "visible" && currentBucket() > lastBucket) {
            checkAndReload(4);
          }
        });
      })();
    </script>
"""
