import { css } from "lit";

// Shared styles. They use Home Assistant's theme variables, so the panel and
// the card follow the user's theme and dark mode.
export const sharedStyles = css`
	:host {
		color: var(--primary-text-color);
		font-family: var(--ha-font-family-body, var(--paper-font-body1_-_font-family, sans-serif));
	}

	a {
		color: var(--primary-color);
	}

	.secondary {
		color: var(--secondary-text-color);
	}
`;

// The look of Home Assistant's ha-dialog for a native modal <dialog>: corner
// radius, background, shadow and scrim. The fallbacks are HA's defaults (or
// close to them), for versions without these variables.
export const dialogSurfaceStyles = css`
	dialog {
		border: none;
		border-radius: var(--ha-dialog-border-radius, var(--ha-border-radius-3xl, 24px));
		color: var(--primary-text-color);
		background: var(
			--ha-dialog-surface-background,
			var(--card-background-color, #fff)
		);
		box-shadow: var(
			--dialog-box-shadow,
			var(--wa-shadow-l, 0 4px 16px rgba(0, 0, 0, 0.4))
		);
	}

	dialog::backdrop {
		background: var(--mdc-dialog-scrim-color, rgba(0, 0, 0, 0.4));
	}
`;

// A native modal <dialog> sized like HA's standard ha-dialog: the medium
// width preset (580px, or what the theme sets), at most 95% of the safe
// screen width and at most the safe screen height minus 80px; full screen,
// clear of notches, on small screens (450px wide or less, or 500px tall or
// less).
export const dialogStyles = css`
	${dialogSurfaceStyles}

	dialog {
		box-sizing: border-box;
		width: min(
			var(--ha-dialog-width-md, 580px),
			var(--ha-dialog-width-full, min(95vw, var(--safe-width, 100vw)))
		);
		max-width: var(--ha-dialog-max-width, var(--safe-width, 100vw));
		max-height: var(
			--ha-dialog-max-height,
			calc(var(--safe-height, 100vh) - var(--ha-space-20, 80px))
		);
		padding: 0;
	}

	dialog[open] {
		display: flex;
		flex-direction: column;
	}

	@media all and (max-width: 450px), all and (max-height: 500px) {
		dialog {
			width: var(--ha-dialog-width-full, 100vw);
			max-width: 100vw;
			height: 100%;
			height: 100dvh;
			max-height: 100%;
			max-height: 100dvh;
			margin: 0;
			padding: var(--safe-area-inset-top, env(safe-area-inset-top, 0px))
				var(--safe-area-inset-right, env(safe-area-inset-right, 0px))
				var(--safe-area-inset-bottom, env(safe-area-inset-bottom, 0px))
				var(--safe-area-inset-left, env(safe-area-inset-left, 0px));
			border-radius: 0;
		}
	}
`;
