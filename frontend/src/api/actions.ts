// Typed wrappers for the skelly_ultra.* actions. All changes go through these
// actions, so the UI and automations share one path.

import type { HomeAssistant } from "../ha-types";
import type { JawSettings, LightSettings } from "./types";

const DOMAIN = "skelly_ultra";

// The actions take a Skelly by device_id (or entity_id), not entry_id
export interface ActionTarget {
	device_id: string;
}

// What send_file and send_file_from_tts return: the file's name on the
// device and its index, for play_file (null if the file list couldn't be
// read afterwards)
export interface SentFile {
	filename: string;
	file_index: number | null;
}

// edit_file's settings; anything left out keeps its current value
export interface FileChanges {
	movements?: string[];
	eye_icon?: number;
	lights?: (Partial<LightSettings> & { channel: number })[];
	light_scene?: number;
}

export interface TtsRequest {
	tts_entity: string;
	message: string;
	target_filename?: string;
	language?: string;
	tts_options?: Record<string, unknown>;
}

// The jaw fields of the actions that send jaw data
const jawFields = (jaw?: JawSettings) =>
	jaw ? { jaw_style: jaw.style, jaw_sensitivity: jaw.sensitivity } : {};

async function call(
	hass: HomeAssistant,
	service: string,
	target: ActionTarget,
	data: Record<string, unknown>,
): Promise<void> {
	// Errors are shown by the caller, not as HA's own notification
	await hass.callService(
		DOMAIN,
		service,
		{ ...target, ...data },
		undefined,
		false,
		false,
	);
}

async function callWithResponse<T>(
	hass: HomeAssistant,
	service: string,
	target: ActionTarget,
	data: Record<string, unknown>,
): Promise<T> {
	const result = (await hass.callService(
		DOMAIN,
		service,
		{ ...target, ...data },
		undefined,
		false,
		true,
	)) as { response: T };
	return result.response;
}

export const playFile = (
	hass: HomeAssistant,
	target: ActionTarget,
	fileIndex: number,
) => call(hass, "play_file", target, { file_index: fileIndex });

export const stopFile = (
	hass: HomeAssistant,
	target: ActionTarget,
	fileIndex: number,
) => call(hass, "stop_file", target, { file_index: fileIndex });

// Erases every file on the Skelly, the default sounds included. The
// action refuses without confirm: true; the panel asks the user first.
export const formatDevice = (hass: HomeAssistant, target: ActionTarget) =>
	call(hass, "format_device", target, { confirm: true });

export const deleteFile = (
	hass: HomeAssistant,
	target: ActionTarget,
	filename: string,
) => call(hass, "delete_file", target, { filename });

export const editFile = (
	hass: HomeAssistant,
	target: ActionTarget,
	filename: string,
	changes: FileChanges,
) => call(hass, "edit_file", target, { filename, ...changes });

// The play order the device reports after set_file_order
export interface FileOrderEntry {
	file_index: number;
	// null if the file isn't in the file list
	filename: string | null;
}

// files: the enabled files, in play order, by name or by file index (file
// indices are unique, names need not be)
export const setFileOrder = (
	hass: HomeAssistant,
	target: ActionTarget,
	files: { filenames: string[] } | { file_indices: number[] },
) =>
	callWithResponse<{ file_order: FileOrderEntry[] }>(
		hass,
		"set_file_order",
		target,
		{ ...files },
	);

// filePath: a media source ID, a URL or a path that HA may read. jaw: how
// to build the jaw data sent after the upload (the defaults if left out)
export const sendFile = (
	hass: HomeAssistant,
	target: ActionTarget,
	filePath: string,
	targetFilename: string,
	jaw?: JawSettings,
) =>
	callWithResponse<SentFile>(hass, "send_file", target, {
		file_path: filePath,
		target_filename: targetFilename,
		...jawFields(jaw),
	});

export const sendFileFromTts = (
	hass: HomeAssistant,
	target: ActionTarget,
	request: TtsRequest,
	jaw?: JawSettings,
) =>
	callWithResponse<SentFile>(hass, "send_file_from_tts", target, {
		...request,
		...jawFields(jaw),
	});

// Rebuilds a file's jaw data from its saved copy in HA's upload folder and
// sends it
export const sendJawData = (
	hass: HomeAssistant,
	target: ActionTarget,
	filename: string,
	jaw: JawSettings,
) => call(hass, "send_jaw_data", target, { filename, ...jawFields(jaw) });

// perform's answer: busy if the Skelly is already performing (nothing is
// said then)
export interface PerformResult {
	status: "ok" | "busy";
}

// Speaks the message in live mode (turned on first if it's off), without
// a mood or movement. Returns once the speech starts playing.
export const sayLive = (
	hass: HomeAssistant,
	target: ActionTarget,
	speech: Omit<TtsRequest, "target_filename">,
) =>
	callWithResponse<PerformResult>(hass, "perform", target, {
		...speech,
		mood: "none",
		movement: ["none"],
		wait_until_done: false,
		// A first connect pairs the Skelly, which can take its own 30 s
		live_mode_timeout: 60,
	});

export const cancelTransfer = (hass: HomeAssistant, target: ActionTarget) =>
	call(hass, "cancel_file_transfer", target, {});

// The message of a failed action or websocket command, for a toast.
// HA rejects with {code, message}; anything else is shown as best we can.
export function errorMessage(err: unknown): string {
	if (err && typeof err === "object" && "message" in err) {
		const message = (err as { message: unknown }).message;
		if (typeof message === "string" && message) {
			return message;
		}
	}
	if (typeof err === "string" && err) {
		return err;
	}
	return "Unknown error";
}
