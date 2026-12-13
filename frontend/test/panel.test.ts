import { afterEach, describe, expect, it, vi } from "vitest";
import "../src/main";
import { PLAY_CONFIRM_MS } from "../src/api/playback";
import type { FilesPayload, SkellyDevice } from "../src/api/types";
import { resetQueues } from "../src/api/upload-queue";
import type { SkAddFileDialog } from "../src/components/sk-add-file-dialog";
import { PANEL_ELEMENT } from "../src/constants";
import {
	ORDER_DEBOUNCE_MS,
	ORDER_SETTLE_MS,
} from "../src/panel/sk-skelly-files";
import devicesFixture from "./fixtures/devices.json";
import filesFixture from "./fixtures/files-payload.json";

type Panel = HTMLElement & {
	hass: unknown;
	narrow: boolean;
	updateComplete: Promise<boolean>;
};

const DEVICE_ID = devicesFixture[0].device_id;

// The fixture, with no transfer running
const idlePayload: FilesPayload = {
	...(filesFixture as FilesPayload),
	transfer: {
		status: "idle",
		in_progress: false,
		progress: 0,
		filename: null,
		error: null,
	},
};

type Updating = HTMLElement & { updateComplete: Promise<boolean> };

// The shadow root of the panel's card for one Skelly (the first by default)
const view = (panel: Panel, index = 0) =>
	(panel.shadowRoot?.querySelectorAll("sk-skelly-files")[index]?.shadowRoot ??
		document.createDocumentFragment()) as ShadowRoot;

const settle = async (panel: Panel) => {
	for (let i = 0; i < 5; i++) {
		await new Promise((resolve) => setTimeout(resolve, 0));
		await panel.updateComplete;
		for (const files of panel.shadowRoot?.querySelectorAll("sk-skelly-files") ??
			[]) {
			await (files as Updating).updateComplete;
		}
		const table = view(panel).querySelector("sk-file-table") as
			| (HTMLElement & { updateComplete: Promise<boolean> })
			| null;
		await table?.updateComplete;
	}
};

function fakeHass(
	devices: SkellyDevice[],
	payload: FilesPayload = idlePayload,
) {
	const subscribed: Record<string, unknown>[] = [];
	const callbacks: ((p: FilesPayload) => void)[] = [];
	const unsubscribe = vi.fn().mockResolvedValue(undefined);
	const connection = {
		connected: true,
		addEventListener: vi.fn(),
		removeEventListener: vi.fn(),
		subscribeMessage: vi.fn(
			async (
				callback: (p: FilesPayload) => void,
				message: Record<string, unknown>,
			) => {
				subscribed.push(message);
				callbacks.push(callback);
				const device = devices.find(
					(d) =>
						d.device_id === message.device_id ||
						d.entry_id === message.entry_id,
				);
				setTimeout(() =>
					callback({
						...payload,
						entry_id: device?.entry_id ?? "?",
						device_id: device?.device_id ?? null,
						name: device?.name ?? "?",
					}),
				);
				return unsubscribe;
			},
		),
	};
	const hass = {
		connection,
		user: { name: "Martin", is_admin: true },
		callWS: vi.fn(async (msg: Record<string, unknown>) =>
			msg.type === "skelly_ultra/devices/list" ? devices : payload,
		),
		callService: vi.fn().mockResolvedValue({ context: {} }),
	};
	// Sends the latest subscription a new payload
	const send = (p: FilesPayload) => callbacks.at(-1)?.(p);
	return { hass, subscribed, unsubscribe, send };
}

// The panel's width, as the stubbed ResizeObserver reports it
let panelWidth = 1000;

class FakeResizeObserver {
	constructor(private readonly callback: ResizeObserverCallback) {}
	observe() {
		this.callback(
			[{ contentRect: { width: panelWidth } } as ResizeObserverEntry],
			this as unknown as ResizeObserver,
		);
	}
	disconnect() {}
}
vi.stubGlobal("ResizeObserver", FakeResizeObserver);

async function showPanel(hass: unknown, width = 1000): Promise<Panel> {
	panelWidth = width;
	const panel = document.createElement(PANEL_ELEMENT) as Panel;
	panel.hass = hass;
	document.body.append(panel);
	await settle(panel);
	return panel;
}

const text = (panel: Panel) =>
	(panel.shadowRoot?.textContent ?? "") +
	(view(panel)?.textContent ?? "") +
	(view(panel).querySelector("sk-file-table")?.shadowRoot?.textContent ?? "") +
	(view(panel).querySelector("sk-transfer-bar")?.shadowRoot?.textContent ?? "");

const table = (panel: Panel) =>
	view(panel).querySelector("sk-file-table")?.shadowRoot as ShadowRoot;

const row = (panel: Panel, fileIndex: number) =>
	table(panel).querySelector(`[data-file-index="${fileIndex}"]`) as HTMLElement;

const button = (panel: Panel, fileIndex: number, cls: string) =>
	row(panel, fileIndex).querySelector(`button.${cls}`) as HTMLButtonElement;

const refreshButton = (panel: Panel) =>
	view(panel).querySelector("button.refresh") as HTMLButtonElement;

const formatButton = (panel: Panel) =>
	view(panel).querySelector("button.format") as HTMLButtonElement;

const confirmDialog = (panel: Panel) =>
	view(panel).querySelector("sk-confirm")?.shadowRoot as ShadowRoot;

function toasts(): string[] {
	const messages: string[] = [];
	window.addEventListener("hass-notification", (ev) => {
		messages.push((ev as CustomEvent<{ message: string }>).detail.message);
	});
	return messages;
}

const one = devicesFixture as SkellyDevice[];

const SANTA_ENTRY = devicesFixture[0].entry_id;
const lily = {
	...devicesFixture[0],
	entry_id: "e2",
	device_id: "d2",
	name: "Lily",
} as SkellyDevice;
const two = [devicesFixture[0] as SkellyDevice, lily];

// The cards shown, one per Skelly
const views = (panel: Panel) =>
	panel.shadowRoot?.querySelectorAll("sk-skelly-files").length ?? 0;

// The picker's checkbox of a Skelly, or its "All" checkbox
const pickBox = (panel: Panel, entryId?: string) =>
	panel.shadowRoot?.querySelector(
		entryId
			? `.picker label[data-entry-id="${entryId}"] input`
			: ".picker label.all input",
	) as HTMLInputElement;

const pick = async (panel: Panel, entryId?: string) => {
	pickBox(panel, entryId).click();
	await settle(panel);
};

const urlDevices = () =>
	new URL(window.location.href).searchParams.getAll("device");

describe("panel", () => {
	afterEach(() => {
		document.body.innerHTML = "";
		localStorage.removeItem("skelly_ultra.panel.skellies");
		history.replaceState(null, "", "/");
	});

	it("shows the files of the only Skelly, enabled ones first in play order", async () => {
		const { hass, subscribed } = fakeHass(one);
		const panel = await showPanel(hass);

		expect(hass.callWS).toHaveBeenCalledWith({
			type: "skelly_ultra/devices/list",
		});
		expect(subscribed).toEqual([
			{ type: "skelly_ultra/files/subscribe", device_id: DEVICE_ID },
		]);
		expect(text(panel)).toContain("Skelly Santa");
		expect(text(panel)).toContain("Live");
		expect(text(panel)).toContain("3.9 MB free");
		expect(text(panel)).toContain("2 files");
		// One Skelly: no picker
		expect(panel.shadowRoot?.querySelector(".picker")).toBeNull();

		const rows = [...table(panel).querySelectorAll("tbody tr")];
		expect(rows.map((r) => r.getAttribute("data-file-index"))).toEqual([
			"1",
			"2",
		]);
		expect(rows[0].querySelector(".position")?.textContent?.trim()).toBe("1");
		expect(rows[1].querySelector(".position")?.textContent?.trim()).toBe("–");
		expect(rows[1].classList.contains("off")).toBe(true);

		// Movement icons and the eye icon come from the profile
		const images = [...rows[0].querySelectorAll(".glyph")].map((i) =>
			i.getAttribute("data-src"),
		);
		expect(images).toEqual([
			"/skelly_ultra/images/skelly/movement_head.png",
			"/skelly_ultra/images/skelly/movement_torso.png",
		]);
		// eye_icon 7 isn't in the fixture's profile: shown as a number
		expect(rows[0].textContent).toContain("7");
		expect(row(panel, 2).querySelector("img")?.getAttribute("src")).toBe(
			"/skelly_ultra/images/skelly/eye_icon_1.png",
		);

		// One swatch per light channel, styled by its effect mode
		const swatches = [...rows[0].querySelectorAll(".swatch")];
		expect(swatches).toHaveLength(2);
		expect(swatches[0].getAttribute("title")).toBe(
			"Torso Light: Static, RGB 255, 0, 0, brightness 255",
		);
		expect(swatches[1].classList.contains("pulse")).toBe(true);
		expect(swatches[1].classList.contains("cycle")).toBe(true);
	});

	it("shows a light scene's two colors in the swatch, moving like its effect", async () => {
		const halloween: FilesPayload = {
			...idlePayload,
			files: idlePayload.files.map((f) =>
				f.file_index === 1 ? { ...f, light_scene: 1 } : f,
			),
		};
		const { hass } = fakeHass(one, halloween);
		const panel = await showPanel(hass);

		const [torso, head] = [
			...row(panel, 1).querySelectorAll(".swatch"),
		] as HTMLElement[];
		// hello.mp3: torso Static, head Pulse at speed 200
		expect(torso.classList.contains("scene")).toBe(true);
		expect(torso.classList.contains("scene-switch")).toBe(true);
		expect(torso.getAttribute("title")).toBe(
			"Torso Light: Halloween scene, Static, brightness 255",
		);
		expect(torso.getAttribute("style")).toContain("--sk-c1: #fd942a");
		expect(torso.getAttribute("style")).toContain("--sk-c2: #7637fd");
		expect(head.classList.contains("scene-fade")).toBe(true);
		expect(head.classList.contains("cycle")).toBe(false);
		// Faster effects animate faster: 200 of 254 is about 1.32 s a cycle
		expect(head.getAttribute("style")).toContain("--sk-duration: 1.32s");
		// A file with the custom scene keeps its own color
		const laugh = row(panel, 2).querySelector(".swatch") as HTMLElement;
		expect(laugh.classList.contains("scene")).toBe(false);
	});

	it("plays and stops a file", async () => {
		const { hass } = fakeHass(one);
		const panel = await showPanel(hass);

		button(panel, 1, "play").click();
		await settle(panel);
		expect(hass.callService).toHaveBeenLastCalledWith(
			"skelly_ultra",
			"play_file",
			{ device_id: DEVICE_ID, file_index: 1 },
			undefined,
			false,
			false,
		);
		expect(row(panel, 1).classList.contains("playing")).toBe(true);

		// Playing another file moves the playing state
		button(panel, 2, "play").click();
		await settle(panel);
		expect(row(panel, 1).classList.contains("playing")).toBe(false);
		expect(row(panel, 2).classList.contains("playing")).toBe(true);

		button(panel, 2, "stop").click();
		await settle(panel);
		expect(hass.callService).toHaveBeenLastCalledWith(
			"skelly_ultra",
			"stop_file",
			{ device_id: DEVICE_ID, file_index: 2 },
			undefined,
			false,
			false,
		);
		expect(row(panel, 2).classList.contains("playing")).toBe(false);
		expect(button(panel, 2, "play")).not.toBeNull();
	});

	describe("playback the Skelly reports", () => {
		// Timers, intervals and the clock are fake; settle with these
		const fakeSettle = async (panel: Panel) => {
			for (let i = 0; i < 5; i++) {
				await vi.advanceTimersByTimeAsync(0);
				await panel.updateComplete;
			}
		};
		const showWithFakeTimers = async (hass: unknown) => {
			vi.useFakeTimers({
				toFake: [
					"setTimeout",
					"clearTimeout",
					"setInterval",
					"clearInterval",
					"Date",
				],
			});
			panelWidth = 1000;
			const panel = document.createElement(PANEL_ELEMENT) as Panel;
			panel.hass = hass;
			document.body.append(panel);
			await fakeSettle(panel);
			return panel;
		};
		const reported = (
			file_index: number,
			duration: number,
			report: number,
			started = Date.now(),
			// HA's clock as it sends the payload
			sent_at = Date.now(),
		): FilesPayload => ({
			...idlePayload,
			entry_id: one[0].entry_id,
			device_id: DEVICE_ID,
			playback: { file_index, duration, started, report },
			sent_at,
		});
		const remaining = (panel: Panel) =>
			table(panel).querySelector(".remaining")?.textContent ?? null;

		afterEach(() => {
			vi.useRealTimers();
		});

		it("counts down a file once the Skelly reports it playing", async () => {
			const { hass, send } = fakeHass(one);
			const panel = await showWithFakeTimers(hass);
			button(panel, 1, "play").click();
			await fakeSettle(panel);
			expect(row(panel, 1).classList.contains("playing")).toBe(true);
			expect(remaining(panel)).toBeNull();

			send(reported(1, 65, 1));
			await fakeSettle(panel);
			expect(remaining(panel)).toBe("1:05");
			expect(button(panel, 1, "stop").title).toBe("Stop (1:05 left)");
			await vi.advanceTimersByTimeAsync(2000);
			await fakeSettle(panel);
			expect(remaining(panel)).toBe("1:03");

			// The Skelly says it ended
			send({ ...reported(1, 65, 1), playback: null });
			await fakeSettle(panel);
			expect(row(panel, 1).classList.contains("playing")).toBe(false);
			expect(remaining(panel)).toBeNull();
			// No message about a file that didn't start
			await vi.advanceTimersByTimeAsync(PLAY_CONFIRM_MS);
			expect(document.body.textContent).not.toContain("didn't start");
		});

		it("counts from when the Skelly reported the file", async () => {
			const { hass, send } = fakeHass(one);
			const panel = await showWithFakeTimers(hass);
			// Opened 50 s into a one-minute file
			send(reported(1, 60, 3, Date.now() - 50_000));
			await fakeSettle(panel);
			expect(remaining(panel)).toBe("0:10");
			// HA's clock 100 s behind this browser's: just started all the same
			const ha = Date.now() - 100_000;
			send(reported(1, 60, 4, ha, ha));
			await fakeSettle(panel);
			expect(remaining(panel)).toBe("1:00");
			// A report of a file that ended already (its end was missed)
			send(reported(2, 60, 5, Date.now() - 70_000));
			await fakeSettle(panel);
			expect(table(panel).querySelector(".playing")).toBeNull();
		});

		it("shows a report for a file once it's in the list", async () => {
			const { hass, send } = fakeHass(one);
			const panel = await showWithFakeTimers(hass);
			const later = reported(9, 30, 5);
			send({ ...later, files: idlePayload.files });
			await fakeSettle(panel);
			expect(table(panel).querySelector(".playing")).toBeNull();
			send({
				...later,
				files: [
					...idlePayload.files,
					{ ...idlePayload.files[0], file_index: 9, name: "new.mp3" },
				],
			});
			await fakeSettle(panel);
			expect(row(panel, 9).classList.contains("playing")).toBe(true);
		});

		it("says when the Skelly doesn't start a file", async () => {
			const messages = toasts();
			const { hass } = fakeHass(one);
			const panel = await showWithFakeTimers(hass);
			button(panel, 1, "play").click();
			await fakeSettle(panel);
			expect(button(panel, 1, "stop")).not.toBeNull();
			await vi.advanceTimersByTimeAsync(PLAY_CONFIRM_MS);
			await fakeSettle(panel);
			expect(button(panel, 1, "play")).not.toBeNull();
			expect(messages).toContain(
				"The Skelly didn't start playing hello.mp3. Try again.",
			);
		});

		it("ends at zero if the Skelly's report of the end is missed", async () => {
			const { hass, send } = fakeHass(one);
			const panel = await showWithFakeTimers(hass);
			send(reported(2, 2, 7));
			await fakeSettle(panel);
			// Played from somewhere else: shown all the same
			expect(row(panel, 2).classList.contains("playing")).toBe(true);
			expect(remaining(panel)).toBe("0:02");
			await vi.advanceTimersByTimeAsync(2000);
			await fakeSettle(panel);
			expect(row(panel, 2).classList.contains("playing")).toBe(false);

			// The same report again changes nothing; a new one plays again
			send(reported(2, 2, 7));
			await fakeSettle(panel);
			expect(row(panel, 2).classList.contains("playing")).toBe(false);
			send(reported(2, 2, 8));
			await fakeSettle(panel);
			expect(row(panel, 2).classList.contains("playing")).toBe(true);
		});
	});

	it("shows a failed action as a toast", async () => {
		const messages = toasts();
		const { hass } = fakeHass(one);
		hass.callService.mockRejectedValueOnce({
			code: "home_assistant_error",
			message: "Device not connected",
		});
		const panel = await showPanel(hass);

		button(panel, 1, "play").click();
		await settle(panel);
		expect(messages).toContain("Couldn't play hello.mp3: Device not connected");
		expect(row(panel, 1).classList.contains("playing")).toBe(false);
		expect(button(panel, 1, "play").disabled).toBe(false);
	});

	it("deletes a file only after confirming", async () => {
		const messages = toasts();
		const { hass } = fakeHass(one);
		const panel = await showPanel(hass);
		const dialog = () =>
			confirmDialog(panel).querySelector("dialog") as HTMLDialogElement;

		button(panel, 2, "delete").click();
		await settle(panel);
		expect(dialog().open).toBe(true);
		expect(dialog().textContent).toContain("Delete laugh.mp3 from the Skelly?");
		(
			confirmDialog(panel).querySelector("button.cancel") as HTMLElement
		).click();
		await settle(panel);
		expect(dialog().open).toBe(false);
		expect(hass.callService).not.toHaveBeenCalled();

		button(panel, 2, "delete").click();
		await settle(panel);
		(
			confirmDialog(panel).querySelector("button.confirm") as HTMLElement
		).click();
		await settle(panel);
		expect(hass.callService).toHaveBeenCalledWith(
			"skelly_ultra",
			"delete_file",
			{ device_id: DEVICE_ID, filename: "laugh.mp3" },
			undefined,
			false,
			false,
		);
		expect(messages).toContain("Deleted laugh.mp3");
	});

	it("reads the files from the device again on Refresh", async () => {
		const { hass } = fakeHass(one);
		const panel = await showPanel(hass);
		refreshButton(panel).click();
		await settle(panel);
		expect(hass.callWS).toHaveBeenLastCalledWith({
			type: "skelly_ultra/files/list",
			device_id: DEVICE_ID,
			refresh: true,
		});
	});

	it("formats the Skelly only after confirming a warning", async () => {
		const messages = toasts();
		const { hass } = fakeHass(one);
		const panel = await showPanel(hass);
		const dialog = () =>
			confirmDialog(panel).querySelector("dialog") as HTMLDialogElement;

		formatButton(panel).click();
		await settle(panel);
		expect(dialog().open).toBe(true);
		expect(dialog().textContent).toContain("Format the Skelly?");
		expect(dialog().textContent).toContain(
			"erases every file on Skelly Santa, the default sounds included",
		);
		(
			confirmDialog(panel).querySelector("button.cancel") as HTMLElement
		).click();
		await settle(panel);
		expect(dialog().open).toBe(false);
		expect(hass.callService).not.toHaveBeenCalled();

		formatButton(panel).click();
		await settle(panel);
		const erase = confirmDialog(panel).querySelector(
			"button.confirm",
		) as HTMLElement;
		expect(erase.textContent?.trim()).toBe("Erase everything");
		expect(erase.classList.contains("destructive")).toBe(true);
		erase.click();
		await settle(panel);
		expect(hass.callService).toHaveBeenCalledWith(
			"skelly_ultra",
			"format_device",
			{ device_id: DEVICE_ID, confirm: true },
			undefined,
			false,
			false,
		);
		expect(messages).toContain("Formatted: the Skelly has no files now");
	});

	it("says why a format failed", async () => {
		const messages = toasts();
		const { hass } = fakeHass(one);
		hass.callService.mockRejectedValueOnce({
			message: "The Skelly is playing a file",
		});
		const panel = await showPanel(hass);
		formatButton(panel).click();
		await settle(panel);
		(
			confirmDialog(panel).querySelector("button.confirm") as HTMLElement
		).click();
		await settle(panel);
		expect(messages).toContain(
			"Couldn't format the Skelly: The Skelly is playing a file",
		);
		expect(formatButton(panel).disabled).toBe(false);
	});

	it("can't format while disconnected, reading or during a transfer", async () => {
		const offline = fakeHass(one, { ...idlePayload, available: false });
		expect(formatButton(await showPanel(offline.hass)).disabled).toBe(true);
		document.body.innerHTML = "";

		const reading = fakeHass(one, { ...idlePayload, refreshing: true });
		expect(formatButton(await showPanel(reading.hass)).disabled).toBe(true);
		document.body.innerHTML = "";

		const sending = fakeHass(one, filesFixture as FilesPayload);
		expect(formatButton(await showPanel(sending.hass)).disabled).toBe(true);
	});

	it("can't format while a file plays", async () => {
		const { hass } = fakeHass(one);
		const panel = await showPanel(hass);
		expect(formatButton(panel).disabled).toBe(false);
		button(panel, 1, "play").click();
		await settle(panel);
		expect(formatButton(panel).disabled).toBe(true);
		expect(formatButton(panel).title).toBe(
			"Stop the file that's playing before formatting",
		);
	});

	it("is read-only except Refresh while the Skelly is disconnected", async () => {
		const { hass } = fakeHass(one, { ...idlePayload, available: false });
		const panel = await showPanel(hass);
		expect(text(panel)).toContain("The Skelly is not connected");
		expect(button(panel, 1, "play").disabled).toBe(true);
		expect(button(panel, 1, "delete").disabled).toBe(true);
		expect(refreshButton(panel).disabled).toBe(false);
	});

	it("shows a transfer's progress and cancels it", async () => {
		const { hass, send } = fakeHass(one, filesFixture as FilesPayload);
		const panel = await showPanel(hass);
		expect(text(panel)).toContain("Sending boo.mp3");
		expect(text(panel)).toContain("42%");
		// The device does one thing at a time
		expect(button(panel, 1, "play").disabled).toBe(true);
		expect(button(panel, 1, "play").title).toBe(
			"Files can't be played, edited, reordered or deleted until the transfer is done.",
		);
		expect(text(panel)).toContain(
			"can't be played, edited, reordered or deleted",
		);

		const bar = view(panel).querySelector("sk-transfer-bar")
			?.shadowRoot as ShadowRoot;
		(bar.querySelector("button") as HTMLButtonElement).click();
		await settle(panel);
		expect(hass.callService).toHaveBeenLastCalledWith(
			"skelly_ultra",
			"cancel_file_transfer",
			{ device_id: DEVICE_ID },
			undefined,
			false,
			false,
		);

		send({
			...(filesFixture as FilesPayload),
			transfer: { ...idlePayload.transfer, status: "cancelled" },
		});
		await settle(panel);
		expect(text(panel)).not.toContain("Sending boo.mp3");
		expect(button(panel, 1, "play").disabled).toBe(false);
	});

	it("shows that the integration is reloading", async () => {
		vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
		try {
			const { hass, send } = fakeHass(one);
			const panel = document.createElement(PANEL_ELEMENT) as Panel;
			panel.hass = hass;
			document.body.append(panel);
			await vi.advanceTimersByTimeAsync(0);
			await vi.advanceTimersByTimeAsync(0);
			send({ ...idlePayload, unloaded: true });
			await vi.advanceTimersByTimeAsync(0);
			await panel.updateComplete;
			expect(text(panel)).toContain("The integration is reloading");
			expect(button(panel, 1, "play").disabled).toBe(true);
		} finally {
			vi.useRealTimers();
		}
	});

	it("leaves out the eye column on profiles without eye icons", async () => {
		const lily: FilesPayload = {
			...idlePayload,
			device_profile: { ...idlePayload.device_profile, eye_icons: [] },
			files: idlePayload.files.map((f) => ({ ...f, eye_icon: null })),
		};
		const { hass } = fakeHass(one, lily);
		const panel = await showPanel(hass);
		const headers = [...table(panel).querySelectorAll("th")].map((th) =>
			th.textContent?.trim(),
		);
		expect(headers).not.toContain("Eye");
		expect(headers).toContain("Movement");
	});

	it("shows the file index and cluster with Details", async () => {
		const { hass } = fakeHass(one);
		const panel = await showPanel(hass);
		expect(text(panel)).not.toContain("1010");
		const toggle = view(panel).querySelector(
			".toggle input",
		) as HTMLInputElement;
		toggle.checked = true;
		toggle.dispatchEvent(new Event("change"));
		await settle(panel);
		expect(text(panel)).toContain("1010");
		expect(localStorage.getItem("skelly_ultra.panel.details")).toBe("1");
		localStorage.removeItem("skelly_ultra.panel.details");
	});

	it("shows each Skelly's live controls, opened per Skelly", async () => {
		const { hass } = fakeHass(two);
		const volume = idlePayload.live_controls.volume_entity as string;
		Object.assign(hass, {
			states: {
				[volume]: { entity_id: volume, state: "40", attributes: {} },
			},
		});
		const panel = await showPanel(hass);
		const controls = (index: number) =>
			view(panel, index).querySelector("sk-live-controls") as HTMLElement & {
				open: boolean;
				shadowRoot: ShadowRoot;
			};
		// Closed until opened, as on the card
		expect(controls(0).open).toBe(false);
		expect(controls(1).open).toBe(false);
		(
			controls(0).shadowRoot.querySelector("button.head") as HTMLButtonElement
		).click();
		await settle(panel);
		expect(controls(0).open).toBe(true);
		expect(controls(1).open).toBe(false);
		const slider = controls(0).shadowRoot.querySelector(
			"input.volume",
		) as HTMLInputElement;
		expect(slider.value).toBe("40");
		slider.value = "70";
		slider.dispatchEvent(new Event("change"));
		expect(hass.callService).toHaveBeenLastCalledWith(
			"number",
			"set_value",
			{ entity_id: volume, value: 70 },
			undefined,
			false,
		);
		expect(localStorage.getItem("skelly_ultra.panel.live_open")).toBe(
			`["${DEVICE_ID}"]`,
		);
		// Remembered for the next visit
		document.body.innerHTML = "";
		const again = await showPanel(hass);
		const openOf = (index: number) =>
			(
				view(again, index).querySelector("sk-live-controls") as HTMLElement & {
					open: boolean;
				}
			).open;
		expect([openOf(0), openOf(1)]).toEqual([true, false]);
		// Closed again: nothing left to remember
		const head = (
			view(again, 0).querySelector("sk-live-controls") as HTMLElement
		).shadowRoot?.querySelector("button.head") as HTMLButtonElement;
		head.click();
		await settle(again);
		expect([openOf(0), openOf(1)]).toEqual([false, false]);
		expect(localStorage.getItem("skelly_ultra.panel.live_open")).toBeNull();
	});

	it("can't use the live controls during a transfer", async () => {
		const { hass } = fakeHass(one, filesFixture as FilesPayload);
		const panel = await showPanel(hass);
		const controls = view(panel).querySelector(
			"sk-live-controls",
		) as HTMLElement & { disabledReason?: string };
		expect(controls.disabledReason).toContain("being sent");
	});

	it("lists the files with a menu on narrow screens", async () => {
		const { hass } = fakeHass(one);
		const panel = await showPanel(hass, 400);
		expect(table(panel).querySelector("table")).toBeNull();
		expect(table(panel).querySelectorAll("li")).toHaveLength(2);

		const menu = row(panel, 2).querySelector("details") as HTMLDetailsElement;
		menu.open = true;
		button(panel, 2, "delete").click();
		await settle(panel);
		expect(menu.open).toBe(false);
		expect(
			(confirmDialog(panel).querySelector("dialog") as HTMLDialogElement).open,
		).toBe(true);
	});

	it("closes a narrow menu on Escape or a click elsewhere", async () => {
		const { hass } = fakeHass(one);
		const panel = await showPanel(hass, 400);
		const menu = row(panel, 1).querySelector("details") as HTMLDetailsElement;

		menu.open = true;
		menu.dispatchEvent(
			new KeyboardEvent("keydown", { key: "Escape", bubbles: true }),
		);
		expect(menu.open).toBe(false);

		menu.open = true;
		document.body.click();
		expect(menu.open).toBe(false);
	});

	it("shows a table on a wide panel even if HA calls the screen narrow", async () => {
		const { hass } = fakeHass(one);
		const panel = document.createElement(PANEL_ELEMENT) as Panel;
		panelWidth = 800;
		panel.hass = hass;
		panel.narrow = true;
		document.body.append(panel);
		await settle(panel);
		expect(table(panel).querySelector("table")).not.toBeNull();
	});

	it("shows every Skelly by default, each in its own card", async () => {
		const { hass, subscribed } = fakeHass(two);
		const panel = await showPanel(hass);

		expect(views(panel)).toBe(2);
		expect(subscribed).toEqual([
			{ type: "skelly_ultra/files/subscribe", device_id: DEVICE_ID },
			{ type: "skelly_ultra/files/subscribe", device_id: "d2" },
		]);
		expect(view(panel, 0).textContent).toContain("Skelly Santa");
		expect(view(panel, 1).textContent).toContain("Lily");
		expect(pickBox(panel).checked).toBe(true);
		expect(pickBox(panel).indeterminate).toBe(false);
		expect(pickBox(panel, SANTA_ENTRY).checked).toBe(true);
		expect(pickBox(panel, "e2").checked).toBe(true);
		expect(urlDevices()).toEqual([]);
	});

	it("shows the Skellies from the URL, and others on request", async () => {
		const { hass, subscribed, unsubscribe } = fakeHass(two);
		history.replaceState(null, "", "/skelly-ultra?device=d2");
		const panel = await showPanel(hass);

		expect(subscribed).toEqual([
			{ type: "skelly_ultra/files/subscribe", device_id: "d2" },
		]);
		expect(views(panel)).toBe(1);
		expect(text(panel)).toContain("Lily");
		expect(pickBox(panel).checked).toBe(false);
		expect(pickBox(panel).indeterminate).toBe(true);
		expect(pickBox(panel, SANTA_ENTRY).checked).toBe(false);
		expect(pickBox(panel, "e2").checked).toBe(true);

		// Ticking Santa too shows all of them, so the URL names none
		await pick(panel, SANTA_ENTRY);
		expect(views(panel)).toBe(2);
		expect(subscribed.at(-1)).toMatchObject({ device_id: DEVICE_ID });
		expect(pickBox(panel).checked).toBe(true);
		expect(urlDevices()).toEqual([]);

		// Unticking Lily leaves Santa
		await pick(panel, "e2");
		expect(unsubscribe).toHaveBeenCalled();
		expect(views(panel)).toBe(1);
		expect(view(panel).textContent).toContain("Skelly Santa");
		expect(urlDevices()).toEqual([DEVICE_ID]);
	});

	it("takes a Skelly's entry_id in the URL too", async () => {
		const { hass } = fakeHass(two);
		history.replaceState(null, "", "/skelly-ultra?device=e2");
		const panel = await showPanel(hass);
		expect(views(panel)).toBe(1);
		expect(view(panel).textContent).toContain("Lily");
		// Picked again, it's named by its device_id
		await pick(panel, SANTA_ENTRY);
		await pick(panel, SANTA_ENTRY);
		expect(urlDevices()).toEqual(["d2"]);
	});

	it("shows several Skellies named in the URL", async () => {
		const third = { ...lily, entry_id: "e3", device_id: "d3", name: "Bones" };
		const { hass } = fakeHass([...two, third]);
		history.replaceState(
			null,
			"",
			`/skelly-ultra?device=d3&device=${DEVICE_ID}&device=gone`,
		);
		const panel = await showPanel(hass);
		// In the order of the list, not of the URL
		expect(views(panel)).toBe(2);
		expect(view(panel, 0).textContent).toContain("Skelly Santa");
		expect(view(panel, 1).textContent).toContain("Bones");
		expect(pickBox(panel).indeterminate).toBe(true);
		// A pick drops the stale id
		await pick(panel, "e2");
		await pick(panel, "e2");
		expect(urlDevices()).toEqual([DEVICE_ID, "d3"]);
	});

	it("remembers the ticked Skellies in this browser", async () => {
		const { hass } = fakeHass(two);
		let panel = await showPanel(hass);
		await pick(panel, SANTA_ENTRY);
		expect(localStorage.getItem("skelly_ultra.panel.skellies")).toBe('["d2"]');

		// Next visit, without the URL: Lily only
		panel.remove();
		history.replaceState(null, "", "/skelly-ultra");
		panel = await showPanel(hass);
		expect(views(panel)).toBe(1);
		expect(view(panel).textContent).toContain("Lily");

		// A card's link wins, and doesn't change what's remembered
		panel.remove();
		history.replaceState(null, "", `/skelly-ultra?device=${DEVICE_ID}`);
		panel = await showPanel(hass);
		expect(views(panel)).toBe(1);
		expect(view(panel).textContent).toContain("Skelly Santa");
		expect(localStorage.getItem("skelly_ultra.panel.skellies")).toBe('["d2"]');

		// All ticked, or none: nothing remembered, so all are shown next time
		await pick(panel);
		expect(localStorage.getItem("skelly_ultra.panel.skellies")).toBeNull();
		await pick(panel, "e2");
		await pick(panel);
		await pick(panel);
		expect(views(panel)).toBe(0);
		expect(localStorage.getItem("skelly_ultra.panel.skellies")).toBeNull();
	});

	it("shows all Skellies if what's remembered isn't valid", async () => {
		const { hass } = fakeHass(two);
		localStorage.setItem("skelly_ultra.panel.skellies", "{oops");
		let panel = await showPanel(hass);
		expect(views(panel)).toBe(2);
		panel.remove();
		localStorage.setItem("skelly_ultra.panel.skellies", "[1,2]");
		panel = await showPanel(hass);
		expect(views(panel)).toBe(2);
	});

	it("shows all Skellies if the URL names none that's still there", async () => {
		const { hass } = fakeHass(two);
		history.replaceState(null, "", "/skelly-ultra?device=gone");
		const panel = await showPanel(hass);
		expect(views(panel)).toBe(2);
		expect(pickBox(panel).checked).toBe(true);
	});

	it("unticks and ticks all Skellies with All", async () => {
		const { hass } = fakeHass(two);
		history.replaceState(null, "", "/skelly-ultra?device=d2");
		const panel = await showPanel(hass);

		// Some ticked: All ticks the rest
		await pick(panel);
		expect(views(panel)).toBe(2);
		expect(pickBox(panel, SANTA_ENTRY).checked).toBe(true);
		expect(urlDevices()).toEqual([]);

		// All ticked: All unticks them
		await pick(panel);
		expect(views(panel)).toBe(0);
		expect(pickBox(panel).checked).toBe(false);
		expect(pickBox(panel).indeterminate).toBe(false);
		expect(pickBox(panel, "e2").checked).toBe(false);
		expect(text(panel)).toContain("No Skelly is ticked");

		await pick(panel, "e2");
		expect(views(panel)).toBe(1);
		expect(urlDevices()).toEqual(["d2"]);
	});

	it("keeps the playing file to its own Skelly's card", async () => {
		const { hass } = fakeHass(two);
		const panel = await showPanel(hass);
		button(panel, 1, "play").click();
		await settle(panel);
		const lilyRow = (fileIndex: number) =>
			view(panel, 1)
				.querySelector("sk-file-table")
				?.shadowRoot?.querySelector(
					`[data-file-index="${fileIndex}"]`,
				) as HTMLElement;
		expect(row(panel, 1).classList.contains("playing")).toBe(true);
		expect(lilyRow(1).classList.contains("playing")).toBe(false);
		expect(hass.callService).toHaveBeenLastCalledWith(
			"skelly_ultra",
			"play_file",
			{ device_id: DEVICE_ID, file_index: 1 },
			undefined,
			false,
			false,
		);
	});

	it("names the Skelly in its toasts while several are shown", async () => {
		const { hass } = fakeHass(two);
		const panel = await showPanel(hass);
		const messages = toasts();
		hass.callService.mockRejectedValueOnce(new Error("Busy"));
		button(panel, 1, "play").click();
		await settle(panel);
		expect(messages.at(-1)).toMatch(/^Skelly Santa: /);

		// One shown: no name
		await pick(panel, "e2");
		hass.callService.mockRejectedValueOnce(new Error("Busy"));
		button(panel, 2, "play").click();
		await settle(panel);
		expect(messages.at(-1)).not.toMatch(/^Skelly Santa: /);
	});

	it("shows the Details columns for every Skelly alike", async () => {
		const { hass } = fakeHass(two);
		const panel = await showPanel(hass);
		const toggle = (index: number) =>
			view(panel, index).querySelector(".toggle input") as HTMLInputElement;
		const details = (index: number) =>
			(
				view(panel, index).querySelector("sk-file-table") as HTMLElement & {
					details: boolean;
				}
			).details;
		toggle(1).click();
		await settle(panel);
		expect(details(0)).toBe(true);
		expect(details(1)).toBe(true);
		expect(toggle(0).checked).toBe(true);
		toggle(0).click();
		await settle(panel);
		expect(details(1)).toBe(false);
		expect(toggle(1).checked).toBe(false);
	});

	it("keeps Stop working during a transfer", async () => {
		const { hass, send } = fakeHass(one);
		const panel = await showPanel(hass);
		button(panel, 1, "play").click();
		await settle(panel);
		send({
			...(filesFixture as FilesPayload),
			entry_id: devicesFixture[0].entry_id,
		});
		await settle(panel);
		expect(button(panel, 1, "stop").disabled).toBe(false);
		expect(button(panel, 2, "play").disabled).toBe(true);
	});

	it("forgets the playing file when the Skelly disconnects or it's replaced", async () => {
		const { hass, send } = fakeHass(one);
		const panel = await showPanel(hass);
		const entry = { ...idlePayload, entry_id: devicesFixture[0].entry_id };

		button(panel, 1, "play").click();
		await settle(panel);
		send({ ...entry, available: false });
		await settle(panel);
		send(entry);
		await settle(panel);
		expect(row(panel, 1).classList.contains("playing")).toBe(false);

		button(panel, 1, "play").click();
		await settle(panel);
		// Another file now has the same index
		send({
			...entry,
			files: entry.files.map((f) =>
				f.file_index === 1 ? { ...f, name: "other.mp3" } : f,
			),
		});
		await settle(panel);
		expect(row(panel, 1).classList.contains("playing")).toBe(false);
	});

	it("keeps a pending action to the Skelly it was started on", async () => {
		const { hass } = fakeHass(two);
		let finish = () => {};
		hass.callService.mockImplementationOnce(
			() =>
				new Promise((resolve) => {
					finish = () => resolve({ context: {} });
				}),
		);
		const panel = await showPanel(hass);
		button(panel, 1, "play").click();
		await settle(panel);
		expect(button(panel, 1, "play").disabled).toBe(true);

		// Santa unticked: Lily's card is the only one
		await pick(panel, SANTA_ENTRY);
		expect(views(panel)).toBe(1);
		// Lily's file 1 isn't busy, and isn't playing once Santa's play returns
		expect(button(panel, 1, "play").disabled).toBe(false);
		finish();
		await settle(panel);
		expect(row(panel, 1).classList.contains("playing")).toBe(false);
	});

	it("says when a transfer failed or was cancelled", async () => {
		const { hass, send } = fakeHass(one);
		const panel = await showPanel(hass);
		const entry = { ...idlePayload, entry_id: devicesFixture[0].entry_id };
		send({
			...entry,
			transfer: {
				...entry.transfer,
				status: "error",
				filename: "boo.mp3",
				error: "Not enough space",
			},
		});
		await settle(panel);
		expect(text(panel)).toContain("Sending boo.mp3 failed: Not enough space");
		send({
			...entry,
			transfer: { ...entry.transfer, status: "cancelled", filename: "boo.mp3" },
		});
		await settle(panel);
		expect(text(panel)).toContain("Sending boo.mp3 was cancelled.");
	});

	it("shows a failed cancel and doesn't cancel twice", async () => {
		const messages = toasts();
		const { hass } = fakeHass(one, filesFixture as FilesPayload);
		let fail = (_err: unknown) => {};
		hass.callService.mockImplementationOnce(
			() =>
				new Promise((_resolve, reject) => {
					fail = reject;
				}),
		);
		const panel = await showPanel(hass);
		const bar = view(panel).querySelector("sk-transfer-bar")
			?.shadowRoot as ShadowRoot;
		const cancel = () => bar.querySelector("button") as HTMLButtonElement;
		cancel().click();
		await settle(panel);
		expect(cancel().disabled).toBe(true);
		expect(cancel().textContent).toContain("Cancelling");
		fail({ message: "No file transfer currently in progress" });
		await settle(panel);
		expect(messages).toContain(
			"Couldn't cancel the transfer: No file transfer currently in progress",
		);
		expect(cancel().disabled).toBe(false);
		expect(hass.callService).toHaveBeenCalledTimes(1);
	});

	it("animates lights by mode name, which differs on Lethal Lily", async () => {
		const lily: FilesPayload = {
			...idlePayload,
			device_profile: {
				...idlePayload.device_profile,
				light_modes: ["Flickering", "Pulsing", "Chasing"],
			},
		};
		const { hass } = fakeHass(one, lily);
		const panel = await showPanel(hass);
		const modes = (fileIndex: number) =>
			[...row(panel, fileIndex).querySelectorAll(".swatch")].map((sw) =>
				["strobe", "pulse"].filter((c) => sw.classList.contains(c)).join(),
			);
		// File 1: Flickering (1) and Chasing (3); file 2: Flickering twice
		expect(modes(1)).toEqual(["strobe", ""]);
		expect(modes(2)).toEqual(["strobe", "strobe"]);
	});

	it("looks for Skellies again while none is loaded", async () => {
		vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
		try {
			const { hass } = fakeHass(one);
			hass.callWS
				.mockRejectedValueOnce({ code: "unknown_command", message: "Unknown" })
				.mockResolvedValueOnce([]);
			const panel = document.createElement(PANEL_ELEMENT) as Panel;
			panel.hass = hass;
			document.body.append(panel);
			await vi.advanceTimersByTimeAsync(0);
			expect(text(panel)).toContain("Couldn't list your Skellies");
			await vi.advanceTimersByTimeAsync(1000);
			expect(text(panel)).toContain("No Skelly is set up");
			await vi.advanceTimersByTimeAsync(2000);
			await vi.advanceTimersByTimeAsync(0);
			await panel.updateComplete;
			expect(text(panel)).toContain("Skelly Santa");
			expect(hass.callWS).toHaveBeenCalledTimes(3);
		} finally {
			vi.useRealTimers();
		}
	});

	it("retries the Skelly list on its backoff, not on every hass update", async () => {
		vi.useFakeTimers({ toFake: ["setTimeout", "clearTimeout"] });
		try {
			const { hass } = fakeHass(one);
			hass.callWS.mockRejectedValue({ code: "unknown_command", message: "x" });
			const panel = document.createElement(PANEL_ELEMENT) as Panel;
			panel.hass = hass;
			document.body.append(panel);
			await vi.advanceTimersByTimeAsync(0);
			// HA sets a new hass object on every state change
			for (let i = 0; i < 5; i++) {
				panel.hass = { ...hass };
				await vi.advanceTimersByTimeAsync(100);
			}
			expect(hass.callWS).toHaveBeenCalledTimes(1);
			await vi.advanceTimersByTimeAsync(1000);
			expect(hass.callWS).toHaveBeenCalledTimes(2);
		} finally {
			vi.useRealTimers();
		}
	});

	describe("edit dialog", () => {
		const editor = (panel: Panel) =>
			view(panel).querySelector("sk-edit-dialog") as HTMLElement & {
				updateComplete: Promise<boolean>;
			};
		const ed = (panel: Panel) => editor(panel).shadowRoot as ShadowRoot;
		const edDialog = (panel: Panel) =>
			ed(panel).querySelector("dialog") as HTMLDialogElement;
		const edButton = (panel: Panel, selector: string) =>
			ed(panel).querySelector(selector) as HTMLButtonElement;
		const flush = async (panel: Panel) => {
			await settle(panel);
			await editor(panel).updateComplete;
		};
		const openEditor = async (panel: Panel, fileIndex = 1) => {
			button(panel, fileIndex, "edit").click();
			await flush(panel);
		};
		const entry = () => ({
			...idlePayload,
			entry_id: devicesFixture[0].entry_id,
		});

		it("saves only what changed", async () => {
			const messages = toasts();
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			await openEditor(panel);
			expect(edDialog(panel).open).toBe(true);
			expect(ed(panel).textContent).toContain("Edit hello.mp3");
			// Nothing changed yet
			expect(edButton(panel, "button.save").disabled).toBe(true);

			edButton(panel, 'button.movement[data-part="all"]').click();
			await flush(panel);
			expect(
				edButton(panel, 'button.movement[data-part="all"]').getAttribute(
					"aria-pressed",
				),
			).toBe("true");
			expect(
				edButton(panel, 'button.movement[data-part="head"]').getAttribute(
					"aria-pressed",
				),
			).toBe("false");

			const brightness = ed(panel).querySelector(
				'fieldset[data-channel="1"] input.brightness',
			) as HTMLInputElement;
			brightness.value = "200";
			brightness.dispatchEvent(new Event("input"));
			await flush(panel);

			edButton(panel, "button.save").click();
			await flush(panel);
			expect(hass.callService).toHaveBeenLastCalledWith(
				"skelly_ultra",
				"edit_file",
				{
					device_id: DEVICE_ID,
					filename: "hello.mp3",
					movements: ["all"],
					lights: [{ channel: 1, brightness: 200 }],
				},
				undefined,
				false,
				false,
			);
			expect(edDialog(panel).open).toBe(false);
			expect(messages).toContain("Saved hello.mp3");
		});

		describe("mouth movement", () => {
			const slider = (panel: Panel) =>
				ed(panel).querySelector("input.jaw-sensitivity") as HTMLInputElement;
			const slide = async (panel: Panel, value: number) => {
				slider(panel).value = String(value);
				slider(panel).dispatchEvent(new Event("input"));
				await flush(panel);
			};

			it("applies a setting without closing the dialog", async () => {
				const messages = toasts();
				const { hass } = fakeHass(one);
				const panel = await showPanel(hass);
				await openEditor(panel);
				expect(ed(panel).querySelector("#jaw")?.textContent).toBe(
					"Mouth movement",
				);
				expect(ed(panel).textContent).toContain(
					"Last sent from Home Assistant: Syllables, 5",
				);
				// Nothing new to send yet
				expect(edButton(panel, "button.apply").disabled).toBe(true);

				await slide(panel, 3);
				expect(edButton(panel, "button.apply").disabled).toBe(false);
				edButton(panel, "button.apply").click();
				await flush(panel);
				expect(hass.callService).toHaveBeenLastCalledWith(
					"skelly_ultra",
					"send_jaw_data",
					{
						device_id: DEVICE_ID,
						filename: "hello.mp3",
						jaw_style: "syllables",
						jaw_sensitivity: 3,
					},
					undefined,
					false,
					false,
				);
				expect(edDialog(panel).open).toBe(true);
				expect(messages).toContain("Sent the mouth movement for hello.mp3");
			});

			it("is sent by Save too", async () => {
				const { hass } = fakeHass(one);
				const panel = await showPanel(hass);
				await openEditor(panel);
				expect(edButton(panel, "button.save").disabled).toBe(true);
				await slide(panel, 8);
				expect(edButton(panel, "button.save").disabled).toBe(false);
				edButton(panel, "button.save").click();
				await flush(panel);
				expect(hass.callService).toHaveBeenLastCalledWith(
					"skelly_ultra",
					"send_jaw_data",
					expect.objectContaining({ jaw_sensitivity: 8 }),
					undefined,
					false,
					false,
				);
				expect(hass.callService).not.toHaveBeenCalledWith(
					"skelly_ultra",
					"edit_file",
					expect.anything(),
					undefined,
					false,
					false,
				);
				expect(edDialog(panel).open).toBe(false);
			});

			it("can't be changed without a saved copy", async () => {
				const { hass } = fakeHass(one);
				const panel = await showPanel(hass);
				await openEditor(panel, 2); // laugh.mp3: no copy, nothing sent yet
				expect(ed(panel).textContent).toContain("There's no saved copy");
				expect(ed(panel).textContent).toContain(
					"Home Assistant hasn't sent mouth movement for this file yet.",
				);
				expect(slider(panel).disabled).toBe(true);
				expect(edButton(panel, "button.apply").disabled).toBe(true);
			});

			it("shows why sending failed and stays open", async () => {
				const { hass } = fakeHass(one);
				const panel = await showPanel(hass);
				await openEditor(panel);
				await slide(panel, 2);
				hass.callService.mockRejectedValueOnce({ message: "Not connected" });
				edButton(panel, "button.apply").click();
				await flush(panel);
				expect(ed(panel).textContent).toContain(
					"Couldn't send the mouth movement: Not connected",
				);
				expect(edDialog(panel).open).toBe(true);
			});
		});

		it("puts what moves on the left, the lights and mouth on the right", async () => {
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			await openEditor(panel);
			const [left, right] = [
				...ed(panel).querySelectorAll(".columns > .column"),
			];
			expect(left.querySelector("#movement")).not.toBeNull();
			expect(left.querySelector("#eye")).not.toBeNull();
			expect(left.querySelector("#scene")).not.toBeNull();
			expect(right.querySelector('fieldset[data-channel="0"]')).not.toBeNull();
			expect(right.querySelector("#jaw")).not.toBeNull();
		});

		it("labels which way the effect speed goes", async () => {
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			await openEditor(panel);
			// hello.mp3's head light pulses, so it has a speed slider
			const head = ed(panel).querySelector(
				'fieldset[data-channel="1"]',
			) as HTMLElement;
			const ends = [...head.querySelectorAll(".speed-end")].map((e) =>
				e.textContent?.trim(),
			);
			expect(ends).toEqual(["Slower", "Faster"]);
			expect(
				head.querySelector("input.speed")?.getAttribute("title"),
			).toContain("faster to the right");
		});

		it("sets a light scene, and hides the color fields it overrides", async () => {
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			await openEditor(panel);
			const light = () =>
				ed(panel).querySelector('fieldset[data-channel="0"]') as HTMLElement;
			expect(light().querySelector("input.color")).not.toBeNull();
			expect(light().querySelector("input.cycle")).not.toBeNull();
			expect(
				edButton(panel, 'button.scene[data-scene="custom"]').getAttribute(
					"aria-pressed",
				),
			).toBe("true");

			edButton(panel, 'button.scene[data-scene="halloween"]').click();
			await flush(panel);
			expect(light().querySelector("input.color")).toBeNull();
			expect(light().querySelector("input.cycle")).toBeNull();
			expect(light().querySelector("select.mode")).not.toBeNull();
			expect(light().textContent).toContain("Pulse fades");

			edButton(panel, "button.save").click();
			await flush(panel);
			expect(hass.callService).toHaveBeenLastCalledWith(
				"skelly_ultra",
				"edit_file",
				{ device_id: DEVICE_ID, filename: "hello.mp3", light_scene: 1 },
				undefined,
				false,
				false,
			);
		});

		it("has no scene choice on firmware without scenes", async () => {
			const noScenes: FilesPayload = {
				...idlePayload,
				files: idlePayload.files.map((f) => ({ ...f, light_scene: null })),
			};
			const { hass } = fakeHass(one, noScenes);
			const panel = await showPanel(hass);
			await openEditor(panel);
			expect(ed(panel).querySelector("button.scene")).toBeNull();
			expect(ed(panel).querySelector("input.color")).not.toBeNull();
		});

		it("shows a failed save in the dialog and keeps the changes", async () => {
			const { hass } = fakeHass(one);
			hass.callService.mockRejectedValueOnce({
				code: "home_assistant_error",
				message: "The device is playing a file",
			});
			const panel = await showPanel(hass);
			await openEditor(panel);
			edButton(panel, 'button.eye[data-value="2"]').click();
			await flush(panel);
			edButton(panel, "button.save").click();
			await flush(panel);
			expect(edDialog(panel).open).toBe(true);
			expect(ed(panel).textContent).toContain(
				"Couldn't save: The device is playing a file",
			);
			expect(edButton(panel, "button.save").disabled).toBe(false);
		});

		it("stops a file it played before saving", async () => {
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			button(panel, 2, "play").click();
			await settle(panel);
			await openEditor(panel);
			edButton(panel, 'button.eye[data-value="2"]').click();
			await flush(panel);
			edButton(panel, "button.save").click();
			await flush(panel);
			const services = hass.callService.mock.calls.map((c) => c[1]);
			expect(services).toEqual(["play_file", "stop_file", "edit_file"]);
			expect(row(panel, 2).classList.contains("playing")).toBe(false);
		});

		it("previews the file with its saved settings", async () => {
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			await openEditor(panel);
			edButton(panel, "button.preview").click();
			await flush(panel);
			expect(hass.callService).toHaveBeenLastCalledWith(
				"skelly_ultra",
				"play_file",
				{ device_id: DEVICE_ID, file_index: 1 },
				undefined,
				false,
				false,
			);
			expect(edButton(panel, "button.preview").textContent).toContain("Stop");
			edButton(panel, "button.preview").click();
			await flush(panel);
			expect(hass.callService.mock.calls.at(-1)?.[1]).toBe("stop_file");
		});

		it("says when the file changed on the Skelly, and takes the new values", async () => {
			const { hass, send } = fakeHass(one);
			const panel = await showPanel(hass);
			await openEditor(panel);
			edButton(panel, 'button.eye[data-value="2"]').click();
			await flush(panel);

			const changed = entry();
			changed.files = changed.files.map((f) =>
				f.file_index === 1 ? { ...f, movements: ["arm"] } : f,
			);
			send(changed);
			await flush(panel);
			expect(ed(panel).textContent).toContain("changed on the Skelly");
			edButton(panel, "button.reload").click();
			await flush(panel);
			expect(ed(panel).textContent).not.toContain("changed on the Skelly");
			expect(
				edButton(panel, 'button.movement[data-part="arm"]').getAttribute(
					"aria-pressed",
				),
			).toBe("true");
			// The user's eye change is gone too
			expect(edButton(panel, "button.save").disabled).toBe(true);
		});

		it("can't save while the Skelly is disconnected or the file is gone", async () => {
			const { hass, send } = fakeHass(one);
			const panel = await showPanel(hass);
			await openEditor(panel);
			edButton(panel, 'button.eye[data-value="2"]').click();
			send({ ...entry(), available: false });
			await flush(panel);
			expect(ed(panel).textContent).toContain("not connected");
			expect(edButton(panel, "button.save").disabled).toBe(true);

			send({
				...entry(),
				files: entry().files.filter((f) => f.file_index !== 1),
			});
			await flush(panel);
			expect(ed(panel).textContent).toContain("no longer on the Skelly");
			expect(edButton(panel, "button.save").disabled).toBe(true);
		});

		it("shows a speed only for moving effects, and no eye icons on Lily", async () => {
			const lilyPayload: FilesPayload = {
				...idlePayload,
				device_profile: {
					...idlePayload.device_profile,
					eye_icons: [],
				},
				files: idlePayload.files.map((f) => ({ ...f, eye_icon: null })),
			};
			const { hass } = fakeHass(one, lilyPayload);
			const panel = await showPanel(hass);
			await openEditor(panel);
			expect(ed(panel).querySelector("button.eye")).toBeNull();
			// Channel 0 is Static, channel 1 Pulse
			expect(
				ed(panel).querySelector('fieldset[data-channel="0"] input.speed'),
			).toBeNull();
			expect(
				ed(panel).querySelector('fieldset[data-channel="1"] input.speed'),
			).not.toBeNull();

			const mode = ed(panel).querySelector(
				'fieldset[data-channel="0"] select.mode',
			) as HTMLSelectElement;
			mode.value = "2";
			mode.dispatchEvent(new Event("change"));
			await flush(panel);
			expect(
				ed(panel).querySelector('fieldset[data-channel="0"] input.speed'),
			).not.toBeNull();
		});

		it("discards the changes on Cancel and Escape", async () => {
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			await openEditor(panel);
			edButton(panel, 'button.eye[data-value="2"]').click();
			await flush(panel);
			edButton(panel, "button.cancel").click();
			await flush(panel);
			expect(edDialog(panel).open).toBe(false);

			await openEditor(panel);
			expect(edButton(panel, "button.save").disabled).toBe(true);
			edButton(panel, 'button.eye[data-value="2"]').click();
			edDialog(panel).dispatchEvent(new Event("cancel"));
			edDialog(panel).close();
			await flush(panel);
			await openEditor(panel);
			expect(
				edButton(panel, 'button.eye[data-value="2"]').getAttribute(
					"aria-pressed",
				),
			).toBe("false");
			expect(hass.callService).not.toHaveBeenCalled();
		});

		it("can't be cancelled while saving, and reports a save it lost", async () => {
			const messages = toasts();
			const { hass } = fakeHass(one);
			let fail = (_err: unknown) => {};
			hass.callService.mockImplementationOnce(
				() =>
					new Promise((_resolve, reject) => {
						fail = reject;
					}),
			);
			const panel = await showPanel(hass);
			await openEditor(panel);
			edButton(panel, 'button.eye[data-value="2"]').click();
			await flush(panel);
			edButton(panel, "button.save").click();
			await flush(panel);
			expect(edButton(panel, "button.cancel").disabled).toBe(true);
			// A browser may still close it (a second Escape)
			edDialog(panel).close();
			edDialog(panel).dispatchEvent(new Event("close"));
			fail({ message: "Lost connection" });
			await flush(panel);
			expect(messages).toContain("Couldn't save hello.mp3: Lost connection");
		});

		it("shows the reloaded effect and clamps typed numbers", async () => {
			const { hass, send } = fakeHass(one);
			const panel = await showPanel(hass);
			await openEditor(panel);
			const mode = () =>
				ed(panel).querySelector(
					'fieldset[data-channel="0"] select.mode',
				) as HTMLSelectElement;
			mode().value = "3";
			mode().dispatchEvent(new Event("change"));
			await flush(panel);
			mode().value = "1";
			mode().dispatchEvent(new Event("change"));
			await flush(panel);

			const changed = entry();
			changed.files = changed.files.map((f) =>
				f.file_index === 1
					? {
							...f,
							lights: f.lights.map((l) =>
								l.channel === 0 ? { ...l, effect_mode: 3 } : l,
							),
						}
					: f,
			);
			send(changed);
			await flush(panel);
			edButton(panel, "button.reload").click();
			await flush(panel);
			expect(mode().value).toBe("3");

			const number = ed(panel).querySelector(
				'fieldset[data-channel="0"] input.brightness-number',
			) as HTMLInputElement;
			number.value = "300";
			number.dispatchEvent(new Event("change"));
			await flush(panel);
			expect(number.value).toBe("255");
		});

		it("previews the file by its current index", async () => {
			const { hass, send } = fakeHass(one);
			const panel = await showPanel(hass);
			await openEditor(panel, 2);
			// Another file was deleted, and the device renumbered
			send({
				...entry(),
				file_order: [],
				files: entry()
					.files.filter((f) => f.file_index === 2)
					.map((f) => ({ ...f, file_index: 1 })),
			});
			await flush(panel);
			edButton(panel, "button.preview").click();
			await flush(panel);
			expect(hass.callService).toHaveBeenLastCalledWith(
				"skelly_ultra",
				"play_file",
				{ device_id: DEVICE_ID, file_index: 1 },
				undefined,
				false,
				false,
			);
		});

		it("goes away when its Skelly is unticked", async () => {
			const { hass } = fakeHass(two);
			const panel = await showPanel(hass);
			await openEditor(panel);
			const dialog = edDialog(panel);
			expect(dialog.open).toBe(true);
			await pick(panel, SANTA_ENTRY);
			expect(dialog.isConnected).toBe(false);
			expect(edDialog(panel).open).toBe(false);
		});
	});

	describe("play order", () => {
		const wait = (ms: number) =>
			new Promise((resolve) => setTimeout(resolve, ms));
		// Past the debounce of the play order writes
		const pause = async (panel: Panel) => {
			await wait(ORDER_DEBOUNCE_MS + 50);
			await settle(panel);
		};
		const checkbox = (panel: Panel, fileIndex: number) =>
			row(panel, fileIndex).querySelector("input.enabled") as HTMLInputElement;
		const click = async (panel: Panel, fileIndex: number) => {
			checkbox(panel, fileIndex).click();
			await settle(panel);
		};
		const shownOrder = (panel: Panel) =>
			[...table(panel).querySelectorAll("tbody tr")].map((r) => [
				Number(r.getAttribute("data-file-index")),
				r.querySelector(".position")?.textContent?.trim(),
			]);
		const orderCalls = (hass: ReturnType<typeof fakeHass>["hass"]) =>
			hass.callService.mock.calls.filter((c) => c[1] === "set_file_order");
		// Three files, all in the play order
		const three: FilesPayload = {
			...idlePayload,
			files: [1, 2, 3].map((file_index) => ({
				...idlePayload.files[0],
				name: `f${file_index}.mp3`,
				file_index,
			})),
			file_order: [1, 2, 3],
		};

		it("puts a file in the play order with its checkbox, after a pause", async () => {
			const { hass, send } = fakeHass(one);
			const panel = await showPanel(hass);
			expect(checkbox(panel, 2).checked).toBe(false);

			await click(panel, 2);
			// Shown at once, written after the pause
			expect(shownOrder(panel)).toEqual([
				[1, "1"],
				[2, "2"],
			]);
			expect(checkbox(panel, 2).checked).toBe(true);
			expect(orderCalls(hass)).toEqual([]);

			await pause(panel);
			expect(orderCalls(hass)).toEqual([
				[
					"skelly_ultra",
					"set_file_order",
					{ device_id: DEVICE_ID, file_indices: [1, 2] },
					undefined,
					false,
					true,
				],
			]);
			// Shown until the Skelly's list comes, then that is shown
			expect(shownOrder(panel)[1]).toEqual([2, "2"]);
			send({
				...idlePayload,
				entry_id: devicesFixture[0].entry_id,
				file_order: [1, 2],
			});
			await settle(panel);
			expect(shownOrder(panel)[1]).toEqual([2, "2"]);
			send({
				...idlePayload,
				entry_id: devicesFixture[0].entry_id,
				file_order: [2],
			});
			await settle(panel);
			expect(shownOrder(panel)).toEqual([
				[2, "1"],
				[1, "–"],
			]);
		});

		it("writes quick changes as one, and nothing if they cancel out", async () => {
			const { hass } = fakeHass(one, three);
			const panel = await showPanel(hass);

			await click(panel, 2);
			await click(panel, 3);
			expect(shownOrder(panel)).toEqual([
				[1, "1"],
				[2, "–"],
				[3, "–"],
			]);
			await pause(panel);
			expect(orderCalls(hass).map((c) => c[2])).toEqual([
				{ device_id: DEVICE_ID, file_indices: [1] },
			]);
		});

		it("writes nothing when a change is undone before the pause", async () => {
			const { hass } = fakeHass(one, three);
			const panel = await showPanel(hass);
			await click(panel, 3);
			await click(panel, 3);
			await pause(panel);
			expect(orderCalls(hass)).toEqual([]);
			expect(shownOrder(panel).map((r) => r[1])).toEqual(["1", "2", "3"]);
		});

		it("keeps the last file in the play order", async () => {
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			expect(checkbox(panel, 1).disabled).toBe(true);
			expect(checkbox(panel, 1).title).toBe(
				"At least one file must stay in the play order",
			);
			expect(checkbox(panel, 2).disabled).toBe(false);
			// A file without a name can't be ordered
			const nameless = fakeHass(one, {
				...idlePayload,
				files: [idlePayload.files[0], { ...idlePayload.files[1], name: " " }],
			});
			const other = await showPanel(nameless.hass);
			expect(checkbox(other, 2).disabled).toBe(true);
		});

		it("goes back to the Skelly's order and says why when the write fails", async () => {
			const messages = toasts();
			const { hass } = fakeHass(one);
			hass.callService.mockRejectedValueOnce({
				code: "home_assistant_error",
				message: "The device is not connected",
			});
			const panel = await showPanel(hass);
			await click(panel, 2);
			await pause(panel);
			expect(orderCalls(hass)).toHaveLength(1);
			expect(shownOrder(panel)).toEqual([
				[1, "1"],
				[2, "–"],
			]);
			expect(checkbox(panel, 2).checked).toBe(false);
			expect(messages).toContain(
				"Couldn't change the play order: The device is not connected",
			);
		});

		it("locks the files while the order is written, and stops a file it played first", async () => {
			const { hass } = fakeHass(one, three);
			const panel = await showPanel(hass);
			button(panel, 1, "play").click();
			await settle(panel);
			let finish = () => {};
			hass.callService.mockImplementation(async (_d, service) =>
				service === "set_file_order"
					? new Promise((resolve) => {
							finish = () => resolve({ context: {}, response: {} });
						})
					: { context: {} },
			);

			await click(panel, 3);
			await pause(panel);
			expect(hass.callService.mock.calls.map((c) => c[1])).toEqual([
				"play_file",
				"stop_file",
				"set_file_order",
			]);
			expect(row(panel, 1).classList.contains("playing")).toBe(false);
			expect(checkbox(panel, 2).disabled).toBe(true);
			expect(checkbox(panel, 2).title).toBe("Saving the play order…");
			expect(button(panel, 2, "play").disabled).toBe(true);
			expect(button(panel, 2, "edit").disabled).toBe(true);

			finish();
			await settle(panel);
			expect(checkbox(panel, 2).disabled).toBe(false);
			expect(button(panel, 2, "play").disabled).toBe(false);
		});

		it("can't be changed during a transfer or while disconnected", async () => {
			const { hass, send } = fakeHass(one, three);
			const panel = await showPanel(hass);
			const entry = { ...three, entry_id: devicesFixture[0].entry_id };
			send({
				...entry,
				transfer: { ...three.transfer, status: "uploading", in_progress: true },
			});
			await settle(panel);
			expect(checkbox(panel, 2).disabled).toBe(true);
			expect(checkbox(panel, 2).title).toContain("reordered");
			send({ ...entry, available: false });
			await settle(panel);
			expect(checkbox(panel, 2).disabled).toBe(true);
		});

		it("moves a dragged file, by its handle", async () => {
			const { hass } = fakeHass(one, three);
			const panel = await showPanel(hass);
			const sk = view(panel).querySelector("sk-file-table") as unknown as {
				_sortable: {
					el: HTMLElement;
					options: Record<string, unknown> & {
						onStart: (ev: unknown) => void;
						onEnd: (ev: unknown) => void;
					};
				};
			};
			const sortable = sk._sortable;
			const tbody = table(panel).querySelector("tbody") as HTMLElement;
			expect(sortable.el).toBe(tbody);
			expect(sortable.options).toMatchObject({
				handle: ".handle",
				draggable: ".on",
				forceFallback: true,
				disabled: false,
			});

			// What Sortable does: the first row is moved to the end
			const item = row(panel, 1);
			sortable.options.onStart({ item });
			tbody.append(item);
			sortable.options.onEnd({
				item,
				from: tbody,
				oldDraggableIndex: 0,
				newDraggableIndex: 2,
			});
			await settle(panel);
			expect(shownOrder(panel)).toEqual([
				[2, "1"],
				[3, "2"],
				[1, "3"],
			]);
			await pause(panel);
			expect(orderCalls(hass).map((c) => c[2])).toEqual([
				{ device_id: DEVICE_ID, file_indices: [2, 3, 1] },
			]);
		});

		type SortableHooks = {
			_sortable: {
				options: Record<string, unknown> & {
					onStart: (ev: unknown) => void;
					onEnd: (ev: unknown) => void;
				};
			};
		};
		const hooks = (panel: Panel) =>
			(view(panel).querySelector("sk-file-table") as unknown as SortableHooks)
				._sortable.options;

		it("doesn't write while a row is still being dragged", async () => {
			const { hass } = fakeHass(one, three);
			const panel = await showPanel(hass);
			await click(panel, 3);
			const tbody = table(panel).querySelector("tbody") as HTMLElement;
			const item = row(panel, 1);
			hooks(panel).onStart({ item });
			// Held past the wait: nothing goes out yet
			await pause(panel);
			expect(orderCalls(hass)).toEqual([]);
			expect(hooks(panel).disabled).toBe(false);
			tbody.append(item);
			hooks(panel).onEnd({
				item,
				from: tbody,
				oldDraggableIndex: 0,
				newDraggableIndex: 1,
			});
			await settle(panel);
			expect(orderCalls(hass)).toEqual([]);
			await pause(panel);
			expect(orderCalls(hass).map((c) => c[2])).toEqual([
				{ device_id: DEVICE_ID, file_indices: [2, 1] },
			]);
		});

		it("drops a row whose file went away during the drag", async () => {
			const { hass, send } = fakeHass(one, three);
			const panel = await showPanel(hass);
			const tbody = table(panel).querySelector("tbody") as HTMLElement;
			const item = row(panel, 1);
			hooks(panel).onStart({ item });
			tbody.append(item);
			send({
				...three,
				entry_id: devicesFixture[0].entry_id,
				files: three.files.slice(1),
				file_order: [2, 3],
			});
			await settle(panel);
			hooks(panel).onEnd({
				item,
				from: tbody,
				oldDraggableIndex: 0,
				newDraggableIndex: 1,
			});
			await settle(panel);
			expect(item.isConnected).toBe(false);
			expect(shownOrder(panel)).toEqual([
				[2, "1"],
				[3, "2"],
			]);
			await pause(panel);
			expect(orderCalls(hass)).toEqual([]);
		});

		it("shows the Skelly's own order when it differs from the one written", async () => {
			const { hass } = fakeHass(one, three);
			hass.callService.mockImplementation(async (_d, service) =>
				service === "set_file_order"
					? {
							context: {},
							response: {
								file_order: [
									{ file_index: 1, filename: "f1.mp3" },
									{ file_index: 2, filename: "f2.mp3" },
									{ file_index: 3, filename: "f3.mp3" },
								],
							},
						}
					: { context: {} },
			);
			const panel = await showPanel(hass);
			await click(panel, 3);
			await pause(panel);
			expect(orderCalls(hass)).toHaveLength(1);
			expect(shownOrder(panel).map((r) => r[1])).toEqual(["1", "2", "3"]);
		});

		it("shows the Skelly's order again if no new file list comes", async () => {
			const { hass } = fakeHass(one, three);
			const panel = await showPanel(hass);
			await click(panel, 3);
			await pause(panel);
			expect(shownOrder(panel)[2]).toEqual([3, "–"]);
			await wait(ORDER_SETTLE_MS);
			await settle(panel);
			expect(shownOrder(panel)[2]).toEqual([3, "3"]);
		});

		it("writes a waiting change before playing a file, without stopping it", async () => {
			const { hass } = fakeHass(one, three);
			const panel = await showPanel(hass);
			button(panel, 1, "play").click();
			await settle(panel);
			await click(panel, 3);
			button(panel, 2, "play").click();
			await settle(panel);
			expect(hass.callService.mock.calls.map((c) => c[1])).toEqual([
				"play_file",
				"stop_file",
				"set_file_order",
				"play_file",
			]);
			expect(row(panel, 2).classList.contains("playing")).toBe(true);
			await pause(panel);
			expect(orderCalls(hass)).toHaveLength(1);
		});

		it("leaves nameless files out of the orders it writes", async () => {
			const { hass } = fakeHass(one, {
				...three,
				files: three.files.map((f) =>
					f.file_index === 2 ? { ...f, name: "" } : f,
				),
			});
			const panel = await showPanel(hass);
			expect(checkbox(panel, 2).title).toContain("takes it out");
			// Its row can't be dragged
			expect(row(panel, 2).querySelector(".handle")).toBeNull();
			expect(row(panel, 2).querySelector(".grip.locked")).not.toBeNull();
			expect(checkbox(panel, 1).disabled).toBe(false);
			expect(hooks(panel).disabled).toBe(false);
			await click(panel, 1);
			await pause(panel);
			expect(orderCalls(hass).map((c) => c[2])).toEqual([
				{ device_id: DEVICE_ID, file_indices: [3] },
			]);
		});

		it("can replace a nameless file that is the only one in the play order", async () => {
			const { hass } = fakeHass(one, {
				...three,
				files: three.files.map((f) =>
					f.file_index === 1 ? { ...f, name: " " } : f,
				),
				file_order: [1],
			});
			const panel = await showPanel(hass);
			expect(checkbox(panel, 1).disabled).toBe(true);
			expect(checkbox(panel, 2).disabled).toBe(false);
			await click(panel, 2);
			await pause(panel);
			expect(orderCalls(hass).map((c) => c[2])).toEqual([
				{ device_id: DEVICE_ID, file_indices: [2] },
			]);
		});

		it("moves the dragged file even if the rows changed during the drag", async () => {
			const { hass, send } = fakeHass(one, three);
			const panel = await showPanel(hass);
			const tbody = table(panel).querySelector("tbody") as HTMLElement;
			const item = row(panel, 3);
			hooks(panel).onStart({ item });
			// Another file arrives at the top of the play order
			send({
				...three,
				entry_id: devicesFixture[0].entry_id,
				files: [
					...three.files,
					{ ...three.files[0], name: "f4.mp3", file_index: 4 },
				],
				file_order: [4, 1, 2, 3],
			});
			await settle(panel);
			// Dropped at the very top
			tbody.prepend(item);
			hooks(panel).onEnd({
				item,
				from: tbody,
				oldDraggableIndex: 2,
				newDraggableIndex: 0,
			});
			await settle(panel);
			await pause(panel);
			expect(orderCalls(hass).map((c) => c[2])).toEqual([
				{ device_id: DEVICE_ID, file_indices: [3, 4, 1, 2] },
			]);
		});

		it("ends a drag when the table turns into a list", async () => {
			const { hass } = fakeHass(one, three);
			const panel = await showPanel(hass);
			await click(panel, 3);
			hooks(panel).onStart({ item: row(panel, 1) });
			(panel as unknown as { _compact: boolean })._compact = true;
			await settle(panel);
			await pause(panel);
			expect(orderCalls(hass).map((c) => c[2])).toEqual([
				{ device_id: DEVICE_ID, file_indices: [1, 2] },
			]);
		});

		it("drops the shown order once a file list came during the write", async () => {
			const { hass, send } = fakeHass(one, three);
			hass.callService.mockImplementation(async (_d, service) => {
				if (service === "set_file_order") {
					// The Skelly's list arrives before the reply, with its own order
					send({
						...three,
						entry_id: devicesFixture[0].entry_id,
						file_order: [2, 1],
					});
				}
				return { context: {} };
			});
			const panel = await showPanel(hass);
			await click(panel, 3);
			await pause(panel);
			expect(shownOrder(panel)).toEqual([
				[2, "1"],
				[1, "2"],
				[3, "–"],
			]);
		});

		it("can't drag with one file in the play order, and has no handle for files out of it", async () => {
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			const sk = view(panel).querySelector("sk-file-table") as unknown as {
				_sortable: { options: { disabled: boolean } };
			};
			expect(sk._sortable.options.disabled).toBe(true);
			expect(row(panel, 2).querySelector(".handle.none")).not.toBeNull();
		});

		it("has handles and checkboxes in the narrow list too", async () => {
			const { hass } = fakeHass(one, three);
			const panel = await showPanel(hass, 400);
			const sk = view(panel).querySelector("sk-file-table") as unknown as {
				_sortable: { el: HTMLElement };
			};
			expect(sk._sortable.el.tagName).toBe("UL");
			expect(row(panel, 2).querySelector(".handle")).not.toBeNull();
			checkbox(panel, 2).click();
			await settle(panel);
			expect(row(panel, 2).classList.contains("off")).toBe(true);
		});

		it("writes a waiting change at once when its Skelly is unticked", async () => {
			const { hass } = fakeHass(two);
			const panel = await showPanel(hass);
			await click(panel, 2);
			await pick(panel, SANTA_ENTRY);
			expect(orderCalls(hass).map((c) => c[2])).toEqual([
				{ device_id: DEVICE_ID, file_indices: [1, 2] },
			]);
			// Lily's table shows Lily's own order
			expect(shownOrder(panel)).toEqual([
				[1, "1"],
				[2, "–"],
			]);
		});
	});

	it("says so when no Skelly is loaded", async () => {
		const { hass, subscribed } = fakeHass([]);
		const panel = await showPanel(hass);
		expect(text(panel)).toContain("No Skelly is set up");
		expect(subscribed).toEqual([]);
	});

	it("unsubscribes when it leaves the page", async () => {
		const { hass, unsubscribe } = fakeHass(one);
		const panel = await showPanel(hass);
		panel.remove();
		expect(unsubscribe).toHaveBeenCalled();
	});

	describe("adding a file", () => {
		const addButton = (panel: Panel) =>
			view(panel).querySelector("button.add") as HTMLButtonElement;
		const addDialog = (panel: Panel) =>
			view(panel).querySelector("sk-add-file-dialog") as HTMLElement & {
				updateComplete: Promise<boolean>;
			};
		const inDialog = (panel: Panel) =>
			addDialog(panel).shadowRoot as ShadowRoot;

		// Opens the dialog and sends a URL as "Scream.mp3"
		async function sendUrl(panel: Panel) {
			addButton(panel).click();
			await settle(panel);
			await addDialog(panel).updateComplete;
			const urlTab = [
				...inDialog(panel).querySelectorAll<HTMLButtonElement>('[role="tab"]'),
			].find((t) => t.textContent?.trim() === "URL") as HTMLButtonElement;
			urlTab.click();
			await addDialog(panel).updateComplete;
			const url = inDialog(panel).querySelector("#url") as HTMLInputElement;
			url.value = "https://x.org/Scream.mp3";
			url.dispatchEvent(new Event("input"));
			await addDialog(panel).updateComplete;
			(
				inDialog(panel).querySelector("button.send") as HTMLButtonElement
			).click();
			await settle(panel);
		}

		it("sends the picked file, points it out and offers to play it", async () => {
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			const notes: { message: string; action?: { action: () => void } }[] = [];
			window.addEventListener("hass-notification", (ev) => {
				notes.push((ev as CustomEvent).detail);
			});
			expect(addButton(panel).disabled).toBe(false);
			hass.callService.mockResolvedValueOnce({
				context: {},
				response: { filename: "Scream.mp3", file_index: 2 },
			});
			await sendUrl(panel);
			expect(hass.callService).toHaveBeenLastCalledWith(
				"skelly_ultra",
				"send_file",
				{
					device_id: DEVICE_ID,
					file_path: "https://x.org/Scream.mp3",
					target_filename: "Scream.mp3",
					jaw_style: "syllables",
					jaw_sensitivity: 5,
				},
				undefined,
				false,
				true,
			);
			expect(row(panel, 2).classList.contains("new")).toBe(true);
			expect(row(panel, 1).classList.contains("new")).toBe(false);
			expect(notes.at(-1)?.message).toBe("Sent Scream.mp3 to the Skelly");

			notes.at(-1)?.action?.action();
			await settle(panel);
			expect(hass.callService).toHaveBeenLastCalledWith(
				"skelly_ultra",
				"play_file",
				{ device_id: DEVICE_ID, file_index: 2 },
				undefined,
				false,
				false,
			);
		});

		it("sends speech with send_file_from_tts", async () => {
			const { hass } = fakeHass(one);
			hass.callService.mockResolvedValue({
				response: { filename: "boo.mp3", file_index: 1 },
			});
			const panel = await showPanel(hass);
			const addDialog = view(panel).querySelector(
				"sk-add-file-dialog",
			) as SkAddFileDialog;
			addDialog.send?.({
				filename: "boo.mp3",
				speech: {
					tts_entity: "tts.piper",
					message: "Boo",
					language: "en_US",
				},
			});
			await settle(panel);
			expect(hass.callService).toHaveBeenCalledWith(
				"skelly_ultra",
				"send_file_from_tts",
				{
					device_id: DEVICE_ID,
					tts_entity: "tts.piper",
					message: "Boo",
					language: "en_US",
					target_filename: "boo.mp3",
				},
				undefined,
				false,
				true,
			);
		});

		it("can't add while sending or during a transfer", async () => {
			const { hass, send } = fakeHass(one);
			const panel = await showPanel(hass);
			let finish: (value: unknown) => void = () => {};
			hass.callService.mockImplementationOnce(
				() => new Promise((resolve) => (finish = resolve)),
			);
			await sendUrl(panel);
			expect(addButton(panel).disabled).toBe(true);
			expect(addButton(panel).title).toBe("A file is being sent to the Skelly");
			finish({
				context: {},
				response: { filename: "Scream.mp3", file_index: null },
			});
			await settle(panel);
			expect(addButton(panel).disabled).toBe(false);

			send({
				...idlePayload,
				entry_id: one[0].entry_id,
				device_id: DEVICE_ID,
				transfer: {
					...idlePayload.transfer,
					status: "uploading",
					in_progress: true,
				},
			});
			await settle(panel);
			expect(addButton(panel).disabled).toBe(true);
		});

		it("sends one file at a time, also to another Skelly", async () => {
			const { hass } = fakeHass(two);
			const panel = await showPanel(hass);
			const notes: { message: string }[] = [];
			window.addEventListener("hass-notification", (ev) => {
				notes.push((ev as CustomEvent).detail);
			});
			let finish: (value: unknown) => void = () => {};
			hass.callService.mockImplementationOnce(
				() => new Promise((resolve) => (finish = resolve)),
			);
			await sendUrl(panel);
			await settle(panel);
			// Lily can't get a file while Santa's is sent
			const lilyAdd = () =>
				view(panel, 1).querySelector("button.add") as HTMLButtonElement;
			expect(lilyAdd().disabled).toBe(true);
			expect(lilyAdd().title).toBe("A file is being sent to another Skelly");
			expect(addButton(panel).disabled).toBe(true);
			finish({
				context: {},
				response: { filename: "Scream.mp3", file_index: 2 },
			});
			await settle(panel);
			expect(lilyAdd().disabled).toBe(false);
			expect(notes.at(-1)?.message).toBe(
				"Skelly Santa: Sent Scream.mp3 to the Skelly",
			);
			// Santa's new file is pointed out in Santa's table, not Lily's
			expect(row(panel, 2).classList.contains("new")).toBe(true);
			expect(
				view(panel, 1)
					.querySelector("sk-file-table")
					?.shadowRoot?.querySelector('[data-file-index="2"]')
					?.classList.contains("new"),
			).toBe(false);
		});

		it("lets other Skellies get files once a send from an unticked card ends", async () => {
			const { hass } = fakeHass(two);
			const panel = await showPanel(hass);
			let finish: (value: unknown) => void = () => {};
			hass.callService.mockImplementationOnce(
				() => new Promise((resolve) => (finish = resolve)),
			);
			await sendUrl(panel);
			await pick(panel, SANTA_ENTRY);
			expect(addButton(panel).disabled).toBe(true);
			finish({ context: {}, response: { filename: "Scream.mp3" } });
			await settle(panel);
			expect(addButton(panel).disabled).toBe(false);
		});

		it("names the Skelly of an unticked card in its toasts, and its Play does nothing", async () => {
			const { hass } = fakeHass(two);
			history.replaceState(null, "", `/skelly-ultra?device=${DEVICE_ID}`);
			// HA's root shows toasts from elements that left the page
			document.body.append(document.createElement("home-assistant"));
			const panel = await showPanel(hass);
			const notes: {
				message: string;
				action?: { action: () => void };
			}[] = [];
			window.addEventListener("hass-notification", (ev) => {
				notes.push((ev as CustomEvent).detail);
			});
			let finish: (value: unknown) => void = () => {};
			hass.callService.mockImplementationOnce(
				() => new Promise((resolve) => (finish = resolve)),
			);
			await sendUrl(panel);
			// Only Lily shown now
			await pick(panel, "e2");
			await pick(panel, SANTA_ENTRY);
			expect(views(panel)).toBe(1);
			finish({
				context: {},
				response: { filename: "Scream.mp3", file_index: 2 },
			});
			await settle(panel);
			const note = notes.at(-1);
			expect(note?.message).toBe("Skelly Santa: Sent Scream.mp3 to the Skelly");
			const calls = hass.callService.mock.calls.length;
			note?.action?.action();
			await settle(panel);
			expect(hass.callService.mock.calls.length).toBe(calls);
		});

		it("keeps Add busy on a card ticked again while its send runs", async () => {
			const { hass } = fakeHass(two);
			const panel = await showPanel(hass);
			let finish: (value: unknown) => void = () => {};
			hass.callService.mockImplementationOnce(
				() => new Promise((resolve) => (finish = resolve)),
			);
			await sendUrl(panel);
			await pick(panel, SANTA_ENTRY);
			await pick(panel, SANTA_ENTRY);
			expect(views(panel)).toBe(2);
			expect(addButton(panel).disabled).toBe(true);
			expect(addButton(panel).title).toBe("A file is being sent to the Skelly");
			finish({ context: {}, response: { filename: "Scream.mp3" } });
			await settle(panel);
			expect(addButton(panel).disabled).toBe(false);
		});

		it("says why sending failed", async () => {
			const { hass } = fakeHass(one);
			const panel = await showPanel(hass);
			const messages = toasts();
			hass.callService.mockRejectedValueOnce({
				code: "home_assistant_error",
				message: "The device is not connected",
			});
			await sendUrl(panel);
			expect(messages.at(-1)).toBe(
				"Couldn't send Scream.mp3: The device is not connected",
			);
			expect(addButton(panel).disabled).toBe(false);
		});

		it("points out small chunks", async () => {
			const small = {
				...idlePayload,
				transfer_settings: {
					...idlePayload.transfer_settings,
					chunk_size: { ...idlePayload.transfer_settings.chunk_size, auto: 20 },
				},
			};
			const { hass, send } = fakeHass(one, small);
			const panel = await showPanel(hass);
			expect(text(panel)).toContain("chunks of 20 bytes");
			// Not with an override
			send({
				...small,
				entry_id: one[0].entry_id,
				device_id: DEVICE_ID,
				transfer_settings: {
					...small.transfer_settings,
					chunk_size: { ...small.transfer_settings.chunk_size, override: true },
				},
			});
			await settle(panel);
			expect(text(panel)).not.toContain("chunks of 20 bytes");
			// The dialog has the settings
			addButton(panel).click();
			await settle(panel);
			expect(
				inDialog(panel).querySelector("sk-transfer-settings"),
			).not.toBeNull();
		});

		it("waits while the Skelly's files are read", async () => {
			const reading = { ...idlePayload, refreshing: true };
			const { hass, send } = fakeHass(one, reading);
			const panel = await showPanel(hass);
			expect(text(panel)).toContain("Reading the Skelly's files…");
			expect(refreshButton(panel).disabled).toBe(true);
			expect(refreshButton(panel).querySelector("ha-icon")?.className).toBe(
				"spin",
			);
			expect(addButton(panel).disabled).toBe(true);
			expect(button(panel, 1, "play").disabled).toBe(true);
			expect(button(panel, 1, "play").title).toContain(
				"until the Skelly's files have been read",
			);

			send({
				...reading,
				entry_id: one[0].entry_id,
				device_id: DEVICE_ID,
				refreshing: false,
			});
			await settle(panel);
			expect(text(panel)).not.toContain("Reading the Skelly's files");
			expect(refreshButton(panel).disabled).toBe(false);
			expect(addButton(panel).disabled).toBe(false);
			expect(button(panel, 1, "play").disabled).toBe(false);
		});

		it("doesn't say there are no files before they're read", async () => {
			const { hass } = fakeHass(one, {
				...idlePayload,
				files: [],
				file_order: [],
				refreshing: true,
			});
			const panel = await showPanel(hass);
			expect(text(panel)).toContain("Reading the Skelly's files…");
			expect(text(panel)).not.toContain("There are no files");
		});

		describe("several files", () => {
			afterEach(() => {
				resetQueues();
			});

			const queueView = (panel: Panel) =>
				view(panel).querySelector("sk-upload-queue")?.shadowRoot ?? null;

			// The fake's send_file: file indices from 3 up, or a failure for
			// names in `failing`
			function sendFiles(
				hass: ReturnType<typeof fakeHass>["hass"],
				failing: string[] = [],
			) {
				let next = 3;
				const sent: string[] = [];
				let release: (() => void) | undefined;
				const gate = { hold: false };
				hass.callService.mockImplementation(
					async (
						_domain: string,
						service: string,
						data: Record<string, unknown>,
					) => {
						if (service !== "send_file") {
							return { context: {} };
						}
						const name = data.target_filename as string;
						sent.push(name);
						if (gate.hold) {
							await new Promise<void>((resolve) => {
								release = resolve;
							});
						}
						if (failing.includes(name)) {
							throw {
								code: "home_assistant_error",
								message: "Transfer failed",
							};
						}
						return {
							context: {},
							response: { filename: name, file_index: next++ },
						};
					},
				);
				return { sent, gate, release: () => release?.() };
			}

			function withUploads(hass: ReturnType<typeof fakeHass>["hass"]) {
				const uploads = vi.fn(
					async (_path: string, init: RequestInit) =>
						new Response(
							JSON.stringify({
								media_content_id: `media-source://media_source/local/skelly_ultra/${
									((init.body as FormData).get("file") as File).name
								}`,
							}),
							{ status: 200 },
						),
				);
				Object.assign(hass, { fetchWithAuth: uploads });
				return uploads;
			}

			const startBatch = (panel: Panel, names: string[]) =>
				(addDialog(panel) as unknown as SkAddFileDialog).sendBatch?.(
					names.map((name) => ({
						file: new File(["x"], `${name}.wav`, { type: "audio/wav" }),
						filename: `${name}.mp3`,
					})),
				);

			it("sends them in turn, shows each one's status and appends them to the play order", async () => {
				const { hass } = fakeHass(one);
				const uploads = withUploads(hass);
				const device = sendFiles(hass);
				device.gate.hold = true;
				const panel = await showPanel(hass);

				startBatch(panel, ["one", "two"]);
				await settle(panel);
				expect(queueView(panel)?.textContent).toContain("Sending file 1 of 2");
				expect(queueView(panel)?.textContent).toContain("Sending…");
				expect(queueView(panel)?.textContent).toContain("Waiting");
				expect(addButton(panel).disabled).toBe(true);

				device.gate.hold = false;
				device.release();
				await vi.waitFor(async () => {
					await settle(panel);
					expect(queueView(panel)?.textContent).toContain("Sent 2 of 2 files");
				});
				expect(uploads).toHaveBeenCalledTimes(2);
				expect(device.sent).toEqual(["one.mp3", "two.mp3"]);
				// The old order ([1]) first, then the new files
				expect(hass.callService).toHaveBeenCalledWith(
					"skelly_ultra",
					"set_file_order",
					{ device_id: DEVICE_ID, file_indices: [1, 3, 4] },
					undefined,
					false,
					true,
				);
				expect(addButton(panel).disabled).toBe(false);

				(
					(queueView(panel) as ShadowRoot).querySelector(
						"button.dismiss",
					) as HTMLButtonElement
				).click();
				await settle(panel);
				expect(queueView(panel)).toBeNull();
			});

			it("goes on after a failure and retries the failed file", async () => {
				const { hass } = fakeHass(one);
				withUploads(hass);
				const failing = ["two.mp3"];
				const device = sendFiles(hass, failing);
				const panel = await showPanel(hass);

				startBatch(panel, ["one", "two", "three"]);
				await vi.waitFor(async () => {
					await settle(panel);
					expect(queueView(panel)?.textContent).toContain(
						"Sent 2 of 3 files, 1 failed",
					);
				});
				expect(queueView(panel)?.textContent).toContain("Transfer failed");
				expect(device.sent).toEqual(["one.mp3", "two.mp3", "three.mp3"]);

				failing.length = 0;
				(
					(queueView(panel) as ShadowRoot).querySelector(
						"li.failed button.retry",
					) as HTMLButtonElement
				).click();
				await vi.waitFor(async () => {
					await settle(panel);
					expect(queueView(panel)?.textContent).toContain("Sent 3 of 3 files");
				});
				expect(device.sent.at(-1)).toBe("two.mp3");
			});

			it("keeps sending while the panel is away", async () => {
				const { hass } = fakeHass(one);
				withUploads(hass);
				const device = sendFiles(hass);
				device.gate.hold = true;
				const panel = await showPanel(hass);
				startBatch(panel, ["one", "two"]);
				await settle(panel);
				panel.remove();

				device.gate.hold = false;
				device.release();
				await vi.waitFor(() =>
					expect(device.sent).toEqual(["one.mp3", "two.mp3"]),
				);

				const again = await showPanel(hass);
				await vi.waitFor(async () => {
					await settle(again);
					expect(queueView(again)?.textContent).toContain("Sent 2 of 2 files");
				});
			});
		});

		it("can't add while the Skelly is disconnected", async () => {
			const { hass } = fakeHass(one, { ...idlePayload, available: false });
			const panel = await showPanel(hass);
			expect(addButton(panel).disabled).toBe(true);
		});
	});
});
