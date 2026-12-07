// Helpers for showing a Skelly's files: the play order, free space and the
// files/list command.

import type { HomeAssistant } from "../ha-types";
import type { FileEntry, FilesPayload, SkellyTarget } from "./types";

// A file as the table shows it
export interface FileRow {
	file: FileEntry;
	// 1-based place in the play order, or null if the file isn't in it
	position: number | null;
}

// The files in the order the table lists them: enabled files first, in play
// order, then the others by file index.
export function orderedFiles(payload: FilesPayload): FileRow[] {
	const place = new Map<number, number>();
	payload.file_order.forEach((fileIndex, i) => {
		if (!place.has(fileIndex)) {
			place.set(fileIndex, i);
		}
	});
	const inOrder: FileEntry[] = [];
	const others: FileEntry[] = [];
	for (const file of payload.files) {
		(place.has(file.file_index) ? inOrder : others).push(file);
	}
	inOrder.sort(
		(a, b) =>
			(place.get(a.file_index) as number) - (place.get(b.file_index) as number),
	);
	others.sort((a, b) => a.file_index - b.file_index);
	return [
		...inOrder.map((file, i) => ({ file, position: i + 1 })),
		...others.map((file) => ({ file, position: null })),
	];
}

// Free space as the device reports it (in KB, 1 MB = 1024 KB), or null if
// it's unknown
export function formatFree(freeKb: number | null): string | null {
	if (freeKb === null || !Number.isFinite(freeKb) || freeKb < 0) {
		return null;
	}
	if (freeKb < 1024) {
		return `${Math.round(freeKb)} KB`;
	}
	return `${(freeKb / 1024).toFixed(1)} MB`;
}

// Cuts a too-long play order to the files the Skelly can hold, and sends
// the live lights and eye icon again (the long order overwrote them).
// Returns the new play order.
export const shortenPlayOrder = (hass: HomeAssistant, target: SkellyTarget) =>
	hass.callWS<{ file_order: number[] }>({
		type: "skelly_ultra/files/shorten_play_order",
		...target,
	});

// Formatting a Skelly takes two steps, so that only a person who confirmed
// it formats: a one-time code (admins only), then the format with that code.
// The code works once, for expires_in seconds.
export const requestFormatCode = (hass: HomeAssistant, target: SkellyTarget) =>
	hass.callWS<{ entry_id: string; code: string; expires_in: number }>({
		type: "skelly_ultra/device/format_code",
		...target,
	});

// Formats the Skelly: its uploaded files go, and it turns show mode on.
// Resolves once it has formatted and its files were read again.
export const formatDevice = (
	hass: HomeAssistant,
	entryId: string,
	code: string,
) =>
	hass.callWS<Record<string, never>>({
		type: "skelly_ultra/device/format",
		entry_id: entryId,
		code,
	});

// Reads the file list from the device again. The subscription gets the new
// list too; the returned payload is the same.
export const refreshFiles = (hass: HomeAssistant, target: SkellyTarget) =>
	hass.callWS<FilesPayload>({
		type: "skelly_ultra/files/list",
		...target,
		refresh: true,
	});
