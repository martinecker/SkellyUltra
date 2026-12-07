// All UI text, in one place so it can be translated later. English only for now.

export const strings = {
	panelTitle: "Skelly",
	openSidebar: "Open the sidebar",
	noDevices: "No Skelly is set up, or none is loaded right now.",
	loadingDevices: "Loading your Skellies…",
	devicesFailed: (message: string) => `Couldn't list your Skellies: ${message}`,
	// Choosing the Skellies to show
	skelliesShown: "Skellies to show",
	allSkellies: "All",
	noneChosen: "No Skelly is ticked. Tick one above to see its files.",
	// A toast about one of several Skellies shown
	skellyToast: (name: string, message: string) => `${name}: ${message}`,
	status: {
		idle: "Not connected",
		connecting: "Connecting…",
		live: "Live",
		reloading: "Integration reloading…",
		error: "Error",
	},
	unavailable:
		"The Skelly is not connected. These are the last known files; refresh once it's back.",
	reloadingNotice:
		"The integration is reloading. The files show again once it's back.",
	noDeviceId:
		"This Skelly has no device in Home Assistant, so its files can't be played or deleted here.",
	// Header
	freeSpace: (free: string) => `${free} free`,
	freeSpaceUnknown: "Free space unknown",
	fileCount: (count: number) => (count === 1 ? "1 file" : `${count} files`),
	refresh: "Refresh",
	refreshTitle: "Read the file list from the Skelly again",
	refreshFailed: (message: string) => `Couldn't refresh the files: ${message}`,
	details: "Details",
	detailsTitle: "Show the file index and cluster of each file",
	// Transfer bar
	transferSending: (name: string | null) =>
		name ? `Sending ${name}` : "Sending a file",
	transferCancel: "Cancel",
	transferCancelling: "Cancelling…",
	transferCancelFailed: (message: string) =>
		`Couldn't cancel the transfer: ${message}`,
	transferBusy:
		"Files can't be played, edited, reordered or deleted until the transfer is done.",
	readingFiles: "Reading the Skelly's files…",
	readingBusy:
		"Files can't be played, edited, reordered or deleted until the Skelly's files have been read.",
	transferFailed: (name: string | null, error: string | null) =>
		`Sending ${name ?? "the file"} failed${error ? `: ${error}` : "."}`,
	transferCancelled: (name: string | null) =>
		`Sending ${name ?? "the file"} was cancelled.`,
	// File table
	noFiles: "There are no files on the Skelly.",
	columnPosition: "#",
	columnName: "Name",
	columnMovement: "Movement",
	columnEye: "Eye",
	columnIndex: "Index",
	columnCluster: "Cluster",
	columnActions: "Actions",
	notInOrder: "Not in the play order",
	positionTitle: (position: number) => `Plays as number ${position}`,
	noMovement: "No movement",
	lightTitle: (
		label: string,
		mode: string,
		rgb: [number, number, number],
		brightness: number,
		colorCycle: boolean,
	) =>
		`${label}: ${mode}, ${
			colorCycle ? "color cycle" : `RGB ${rgb.join(", ")}`
		}, brightness ${brightness}`,
	lightOff: (label: string) => `${label}: off`,
	play: "Play",
	stop: "Stop",
	delete: "Delete",
	moreActions: "More actions",
	playing: "Playing",
	remaining: (seconds: number) =>
		`${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`,
	stopRemaining: (left: string) => `Stop (${left} left)`,
	playNotStarted: (name: string) =>
		`The Skelly didn't start playing ${name}. Try again.`,
	playFailed: (name: string, message: string) =>
		`Couldn't play ${name}: ${message}`,
	stopFailed: (name: string, message: string) =>
		`Couldn't stop ${name}: ${message}`,
	deleteFailed: (name: string, message: string) =>
		`Couldn't delete ${name}: ${message}`,
	deleted: (name: string) => `Deleted ${name}`,
	edit: "Edit",
	// Play order
	columnEnabledTitle: "In the play order",
	enabledLabel: (name: string) => `Play ${name} in the play order`,
	enableTitle: "Add to the play order, at the end",
	disableTitle: "Take out of the play order",
	lastEnabled: "At least one file must stay in the play order",
	orderFull: (max: number) =>
		`At most ${max} files can be enabled. Disable one first.`,
	orderTooLongLocked: "Too many files are enabled: use Fix play order first",
	enabledCount: (count: number, max: number) => `Enabled ${count}/${max}`,
	orderTooLong: (length: number, max: number) =>
		`This Skelly has ${length} files in its play order, but it holds at most ${max}. The extra entries overwrite its live settings, so its lights, movement and MODE button can stop working after a restart.`,
	orderRepairNeeded:
		"This Skelly's play order was longer than it holds, which overwrote its live settings, and they haven't been sent again yet.",
	shortenOrder: "Fix play order",
	shortenOrderTitle: (max: number) =>
		`Keep the first ${max} files enabled and send the live lights and eye icon again`,
	shortenOrderDone: (max: number) =>
		`Play order cut to ${max} files and live settings sent. Set the movement again if it stays off.`,
	shortenOrderFailed: (message: string) =>
		`Couldn't fix the play order: ${message}`,
	namelessFile: "A file without a name can't be put in the play order",
	namelessInOrder:
		"This file has no name, so the Skelly can't order it: any change to the play order takes it out",
	dragTitle: "Drag to change the play order",
	orderSaving: "Saving the play order…",
	orderFailed: (message: string) =>
		`Couldn't change the play order: ${message}`,
	// Edit dialog
	editTitle: (name: string) => `Edit ${name}`,
	editEye: "Eye icon",
	editAllTitle: "Everything moves; turns the single parts off",
	editBrightness: "Brightness",
	editColor: "Color",
	editEffect: "Effect",
	editSpeed: "Effect speed",
	editColorCycle: "Color cycle",
	// Light scenes (Custom, Halloween, Christmas), on firmware that has them
	lightScene: "Light scene",
	sceneColorsTitle: "The light scene plays its own colors",
	sceneColorsHint:
		"The scene plays its own colors. Brightness, effect and speed still apply.",
	sceneUnknown: (value: number) => `Scene ${value}`,
	editPreview: "Preview",
	editPreviewTitle: "Play the file with its saved settings",
	editNothing: "Nothing changed yet",
	editChanged:
		"This file's settings changed on the Skelly since you opened it.",
	editReload: "Use the new settings",
	editGone: "This file is no longer on the Skelly.",
	editDisconnected: "The Skelly is not connected, so changes can't be saved.",
	editWaiting: "Waiting for the Skelly's files…",
	editFailed: (message: string) => `Couldn't save: ${message}`,
	editFailedFor: (name: string, message: string) =>
		`Couldn't save ${name}: ${message}`,
	save: "Save",
	saving: "Saving…",
	saved: (name: string) => `Saved ${name}`,
	// Add file
	addFile: "Add file",
	addFileTitle: "Send a new file to the Skelly",
	addBusy: "A file is being sent to the Skelly",
	addBusyOther: "A file is being sent to another Skelly",
	addDisconnected: "The Skelly is not connected, so files can't be added.",
	addDialogTitle: "Add a file",
	tabUpload: "Upload",
	tabMedia: "Media library",
	tabUrl: "URL",
	tabTts: "Text to speech",
	// Text to speech
	ttsLoading: "Loading the text-to-speech engines…",
	ttsLoadFailed: (message: string) =>
		`Couldn't list the text-to-speech engines: ${message}`,
	ttsNoEngines:
		"Home Assistant has no text-to-speech engine. Add one (e.g. Piper or Google Translate) under Settings › Devices & services.",
	ttsNoEntityEngines:
		"Home Assistant has no text-to-speech entity. Add one (e.g. Piper or Google Translate) under Settings › Devices & services.",
	ttsEngine: "Engine",
	ttsLanguage: "Language",
	ttsVoice: "Voice",
	ttsVoiceDefault: "Engine default",
	ttsMessage: "Message",
	ttsNoMessage: "Type a message to speak",
	ttsVoicesLoading: "Loading the voices…",
	ttsPreviewNoAudio:
		"the engine sent no audio. Check its setup, sign-in or quota in Home Assistant.",
	ttsAdvanced: "Advanced: extra TTS options",
	ttsOptionsHint:
		'Options the engine takes, in YAML, one "key: value" per line. The voice picked above is added as "voice".',
	ttsOptionsEditorLoading: "Loading Home Assistant's YAML editor…",
	ttsOptionsEditorMissing:
		"Home Assistant's YAML editor didn't load, so extra options can't be added. Reload the page to try again.",
	ttsCompactOptions: "The extra options set under the gear are used too.",
	ttsOptionsYaml: "The extra options aren't valid YAML",
	ttsOptionsMapping: 'The extra options must be "key: value" lines',
	ttsPreview: "Preview",
	ttsPreviewing: "Speaking…",
	ttsPreviewTitle: "Listen here first (a separate text-to-speech request)",
	ttsPreviewNote:
		"A preview is a separate request to the engine, which counts against paid plans like ElevenLabs. Sending speaks the message again.",
	ttsPreviewFailed: (message: string) => `Couldn't preview: ${message}`,
	filenameLabel: "Name on the Skelly",
	filenameEmpty: "Enter a name",
	filenameSlash: "The name can't contain /",
	filenameLong: (max: number) =>
		`The name can be at most ${max} characters long, .mp3 included`,
	filenameReplaces:
		"Will replace the existing file; its lights, eye and movement settings are kept.",
	uploadChoose: "Choose an audio file, or drop one here",
	uploadChosen: (name: string, size: string) => `${name} (${size})`,
	uploadType: "That isn't an audio file.",
	uploadName:
		"Home Assistant doesn't take file names with ~, .. or slashes. Rename the file first.",
	uploadRefused: "Home Assistant refused the file or its name.",
	uploadSize: (max: string) =>
		`The file is larger than ${max}, the most Home Assistant takes.`,
	uploadNoFolder:
		"Home Assistant has no local media folder to upload to. Pick a file from the media library or enter a URL instead.",
	uploadSaved:
		"Uploaded files are kept in Media › My media › skelly_ultra, so you can send them again from the media library.",
	uploadNotAllowed: "Only administrators can upload files.",
	uploadTooLarge: "Home Assistant refused the file as too large.",
	uploadFailed: (message: string) => `Couldn't upload the file: ${message}`,
	uploading: "Uploading…",
	urlLabel: "Address of an audio file",
	urlInvalid: "Enter an address that starts with http:// or https://",
	mediaHome: "Media",
	mediaUp: "Back",
	mediaEmpty: "No folders or audio files here.",
	mediaLoading: "Loading…",
	mediaFailed: (message: string) => `Couldn't open the folder: ${message}`,
	mediaPick: "Pick an audio file",
	send: "Send",
	sendFailed: (name: string, message: string) =>
		`Couldn't send ${name}: ${message}`,
	sent: (name: string) => `Sent ${name} to the Skelly`,
	playNow: "Play",
	// Transfer settings
	transferSettings: "Transfer settings",
	chunkOverride: "Override chunk size",
	chunkAuto: (bytes: number | null) =>
		bytes === null
			? "Automatic: set by the connection once the Skelly is connected"
			: `Automatic: ${bytes} bytes, set by the connection`,
	chunkUnit: "bytes",
	chunkSmall: (bytes: number) =>
		`Chunks of ${bytes} bytes make transfers slow. An override of 250 is usually much faster; if transfers then fail, go lower.`,
	smallChunksNotice: (bytes: number) =>
		`Files are sent in chunks of ${bytes} bytes, which makes transfers slow. You can override the chunk size under Add file › Transfer settings.`,
	delayOverride: "Override chunk delay",
	delayDefault: (ms: number) => `Automatic: ${ms} ms between chunks`,
	delayUnit: "ms",
	bitrateOverride: "Override bitrate",
	bitrateDefault: (bitrate: string) => `Automatic: ${bitrate}`,
	settingsNotApplied:
		"The Skelly didn't take the change. Check that it's connected.",
	settingsFailed: (message: string) =>
		`Couldn't change the transfer settings: ${message}`,
	// Delete confirmation
	deleteTitle: "Delete file?",
	deleteMessage: (name: string) =>
		`Delete ${name} from the Skelly? This can't be undone.`,
	cancel: "Cancel",
	// Format
	format: "Format…",
	formatButtonTitle:
		"Delete every uploaded file from this Skelly and put it into show mode",
	formatBusy:
		"Wait until the Skelly is connected and no file is being read or sent",
	formatTitle: (name: string) => `Format ${name}?`,
	formatMessage: "A format can't be undone. It:",
	formatDetails: [
		"deletes every uploaded file, with its light, movement and eye settings (the Skelly's own default sounds normally stay)",
		"sets the Bluetooth and live names back to their defaults",
		"puts the Skelly into show mode. To leave show mode, hold the mode button on the Skelly for 7-10 seconds. It takes no uploads until then.",
	],
	formatConfirm: "Format",
	formatting: "Formatting…",
	formatDone: (name: string) =>
		`Formatted ${name}. Hold its mode button for 7-10 seconds to leave show mode.`,
	formatFailed: (message: string) => `The format didn't complete: ${message}`,
	formatOther: "Wait until the other Skelly has formatted",
	// Live controls (panel and card)
	liveControls: "Live controls",
	liveNone:
		"No live controls: the Skelly's eye icon, movement, light and volume entities are disabled in Home Assistant.",
	liveLights: "Lights",
	liveLightOn: "On",
	liveColorOff: "Color; picking one turns the light on",
	liveMove: "Move",
	liveMoveTitle: "Move the ticked parts once more",
	liveMoveNone: "Tick a part to move first",
	liveVolume: "Volume",
	liveFailed: (message: string) => `Couldn't change the Skelly: ${message}`,
	liveBusyTransfer:
		"A file is being sent to the Skelly; try again once it's done.",
	// Card
	cardNoDevice: "Pick a Skelly in the card's settings.",
	cardUnknownDevice:
		"This Skelly isn't set up or loaded in Home Assistant right now.",
	cardOpenPanel: (name: string) => `Open ${name} in the Skelly panel`,
	cardSay: "Say something",
	cardMoreOptions: "Engine, language, voice and extra options",
	cardSayButton: "Say",
	cardSayTitle: "Speak the message through the Skelly in live mode",
	cardSaying: "Saying…",
	cardLiveConnecting: "Connecting live mode…",
	cardSayFailed: (message: string) => `Couldn't say it: ${message}`,
	cardSayBusy: "The Skelly is already saying something.",
	cardLive: "Live mode",
	cardLiveOn: "Live mode is on. Turn it off",
	cardLiveOff: "Live mode is off. Turn it on",
	cardLiveWait: "Live mode is connecting. Turn it off",
	cardLiveNotConnected:
		"Live mode didn't connect. The Home Assistant log says why.",
	cardLiveFailed: (message: string) => `Couldn't switch live mode: ${message}`,
	cardLiveOffHint: "Live mode is off. Say turns it on first.",
	cardLiveMissing:
		"Say needs live mode. Enable the Skelly's Live Mode Speaker and Live Mode entities in Home Assistant.",
	cardNotConnected: "The Skelly is not connected",
	cardUnavailable:
		"The Skelly is not connected. These are the last known files.",
	cardNoFiles: "No files in the play order.",
	cardManage: "Manage files",
	cardBusyTransfer: "A file is being sent to the Skelly",
	cardBusyReading: "Reading the Skelly's files…",
	// Card editor
	editorDevice: "Skelly",
	editorTtsEntity: "Text-to-speech engine",
	editorTtsEntityHelper: "A TTS entity. Leave empty to use the last one used.",
	editorShowTts: "Show the text-to-speech box",
	editorShowFiles: "Show files",
	editorMaxFiles: "Files to show",
	editorShowLive: "Show the live controls (eye icon, movement, lights, volume)",
	cardName: "Skelly Ultra",
	cardDescription:
		"Shows a Skelly's status, says text through it and plays its files.",
} as const;
