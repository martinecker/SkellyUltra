// node_modules/@lit/reactive-element/css-tag.js
var e = globalThis, t = e.ShadowRoot && (e.ShadyCSS === void 0 || e.ShadyCSS.nativeShadow) && "adoptedStyleSheets" in Document.prototype && "replace" in CSSStyleSheet.prototype, n = Symbol(), r = /* @__PURE__ */ new WeakMap(), i = class {
	constructor(e, t, r) {
		if (this._$cssResult$ = !0, r !== n) throw Error("CSSResult is not constructable. Use `unsafeCSS` or `css` instead.");
		this.cssText = e, this.t = t;
	}
	get styleSheet() {
		let e = this.o, n = this.t;
		if (t && e === void 0) {
			let t = n !== void 0 && n.length === 1;
			t && (e = r.get(n)), e === void 0 && ((this.o = e = new CSSStyleSheet()).replaceSync(this.cssText), t && r.set(n, e));
		}
		return e;
	}
	toString() {
		return this.cssText;
	}
}, a = (e) => new i(typeof e == "string" ? e : e + "", void 0, n), o = (e, ...t) => new i(e.length === 1 ? e[0] : t.reduce((t, n, r) => t + ((e) => {
	if (!0 === e._$cssResult$) return e.cssText;
	if (typeof e == "number") return e;
	throw Error("Value passed to 'css' function must be a 'css' function result: " + e + ". Use 'unsafeCSS' to pass non-literal values, but take care to ensure page security.");
})(n) + e[r + 1], e[0]), e, n), s = (n, r) => {
	if (t) n.adoptedStyleSheets = r.map((e) => e instanceof CSSStyleSheet ? e : e.styleSheet);
	else for (let t of r) {
		let r = document.createElement("style"), i = e.litNonce;
		i !== void 0 && r.setAttribute("nonce", i), r.textContent = t.cssText, n.appendChild(r);
	}
}, c = t ? (e) => e : (e) => e instanceof CSSStyleSheet ? ((e) => {
	let t = "";
	for (let n of e.cssRules) t += n.cssText;
	return a(t);
})(e) : e, { is: l, defineProperty: u, getOwnPropertyDescriptor: d, getOwnPropertyNames: f, getOwnPropertySymbols: p, getPrototypeOf: m } = Object, h = globalThis, ee = h.trustedTypes, g = ee ? ee.emptyScript : "", te = h.reactiveElementPolyfillSupport, _ = (e, t) => e, ne = {
	toAttribute(e, t) {
		switch (t) {
			case Boolean:
				e = e ? g : null;
				break;
			case Object:
			case Array: e = e == null ? e : JSON.stringify(e);
		}
		return e;
	},
	fromAttribute(e, t) {
		let n = e;
		switch (t) {
			case Boolean:
				n = e !== null;
				break;
			case Number:
				n = e === null ? null : Number(e);
				break;
			case Object:
			case Array: try {
				n = JSON.parse(e);
			} catch {
				n = null;
			}
		}
		return n;
	}
}, re = (e, t) => !l(e, t), ie = {
	attribute: !0,
	type: String,
	converter: ne,
	reflect: !1,
	useDefault: !1,
	hasChanged: re
};
Symbol.metadata ??= Symbol("metadata"), h.litPropertyMetadata ??= /* @__PURE__ */ new WeakMap();
var ae = class extends HTMLElement {
	static addInitializer(e) {
		this._$Ei(), (this.l ??= []).push(e);
	}
	static get observedAttributes() {
		return this.finalize(), this._$Eh && [...this._$Eh.keys()];
	}
	static createProperty(e, t = ie) {
		if (t.state && (t.attribute = !1), this._$Ei(), this.prototype.hasOwnProperty(e) && ((t = Object.create(t)).wrapped = !0), this.elementProperties.set(e, t), !t.noAccessor) {
			let n = Symbol(), r = this.getPropertyDescriptor(e, n, t);
			r !== void 0 && u(this.prototype, e, r);
		}
	}
	static getPropertyDescriptor(e, t, n) {
		let { get: r, set: i } = d(this.prototype, e) ?? {
			get() {
				return this[t];
			},
			set(e) {
				this[t] = e;
			}
		};
		return {
			get: r,
			set(t) {
				let a = r?.call(this);
				i?.call(this, t), this.requestUpdate(e, a, n);
			},
			configurable: !0,
			enumerable: !0
		};
	}
	static getPropertyOptions(e) {
		return this.elementProperties.get(e) ?? ie;
	}
	static _$Ei() {
		if (this.hasOwnProperty(_("elementProperties"))) return;
		let e = m(this);
		e.finalize(), e.l !== void 0 && (this.l = [...e.l]), this.elementProperties = new Map(e.elementProperties);
	}
	static finalize() {
		if (this.hasOwnProperty(_("finalized"))) return;
		if (this.finalized = !0, this._$Ei(), this.hasOwnProperty(_("properties"))) {
			let e = this.properties, t = [...f(e), ...p(e)];
			for (let n of t) this.createProperty(n, e[n]);
		}
		let e = this[Symbol.metadata];
		if (e !== null) {
			let t = litPropertyMetadata.get(e);
			if (t !== void 0) for (let [e, n] of t) this.elementProperties.set(e, n);
		}
		this._$Eh = /* @__PURE__ */ new Map();
		for (let [e, t] of this.elementProperties) {
			let n = this._$Eu(e, t);
			n !== void 0 && this._$Eh.set(n, e);
		}
		this.elementStyles = this.finalizeStyles(this.styles);
	}
	static finalizeStyles(e) {
		let t = [];
		if (Array.isArray(e)) {
			let n = new Set(e.flat(1 / 0).reverse());
			for (let e of n) t.unshift(c(e));
		} else e !== void 0 && t.push(c(e));
		return t;
	}
	static _$Eu(e, t) {
		let n = t.attribute;
		return !1 === n ? void 0 : typeof n == "string" ? n : typeof e == "string" ? e.toLowerCase() : void 0;
	}
	constructor() {
		super(), this._$Ep = void 0, this.isUpdatePending = !1, this.hasUpdated = !1, this._$Em = null, this._$Ev();
	}
	_$Ev() {
		this._$ES = new Promise((e) => this.enableUpdating = e), this._$AL = /* @__PURE__ */ new Map(), this._$E_(), this.requestUpdate(), this.constructor.l?.forEach((e) => e(this));
	}
	addController(e) {
		(this._$EO ??= /* @__PURE__ */ new Set()).add(e), this.renderRoot !== void 0 && this.isConnected && e.hostConnected?.();
	}
	removeController(e) {
		this._$EO?.delete(e);
	}
	_$E_() {
		let e = /* @__PURE__ */ new Map(), t = this.constructor.elementProperties;
		for (let n of t.keys()) this.hasOwnProperty(n) && (e.set(n, this[n]), delete this[n]);
		e.size > 0 && (this._$Ep = e);
	}
	createRenderRoot() {
		let e = this.shadowRoot ?? this.attachShadow(this.constructor.shadowRootOptions);
		return s(e, this.constructor.elementStyles), e;
	}
	connectedCallback() {
		this.renderRoot ??= this.createRenderRoot(), this.enableUpdating(!0), this._$EO?.forEach((e) => e.hostConnected?.());
	}
	enableUpdating(e) {}
	disconnectedCallback() {
		this._$EO?.forEach((e) => e.hostDisconnected?.());
	}
	attributeChangedCallback(e, t, n) {
		this._$AK(e, n);
	}
	_$ET(e, t) {
		let n = this.constructor.elementProperties.get(e), r = this.constructor._$Eu(e, n);
		if (r !== void 0 && !0 === n.reflect) {
			let i = (n.converter?.toAttribute === void 0 ? ne : n.converter).toAttribute(t, n.type);
			this._$Em = e, i == null ? this.removeAttribute(r) : this.setAttribute(r, i), this._$Em = null;
		}
	}
	_$AK(e, t) {
		let n = this.constructor, r = n._$Eh.get(e);
		if (r !== void 0 && this._$Em !== r) {
			let e = n.getPropertyOptions(r), i = typeof e.converter == "function" ? { fromAttribute: e.converter } : e.converter?.fromAttribute === void 0 ? ne : e.converter;
			this._$Em = r;
			let a = i.fromAttribute(t, e.type);
			this[r] = a ?? this._$Ej?.get(r) ?? a, this._$Em = null;
		}
	}
	requestUpdate(e, t, n, r = !1, i) {
		if (e !== void 0) {
			let a = this.constructor;
			if (!1 === r && (i = this[e]), n ??= a.getPropertyOptions(e), !((n.hasChanged ?? re)(i, t) || n.useDefault && n.reflect && i === this._$Ej?.get(e) && !this.hasAttribute(a._$Eu(e, n)))) return;
			this.C(e, t, n);
		}
		!1 === this.isUpdatePending && (this._$ES = this._$EP());
	}
	C(e, t, { useDefault: n, reflect: r, wrapped: i }, a) {
		n && !(this._$Ej ??= /* @__PURE__ */ new Map()).has(e) && (this._$Ej.set(e, a ?? t ?? this[e]), !0 !== i || a !== void 0) || (this._$AL.has(e) || (this.hasUpdated || n || (t = void 0), this._$AL.set(e, t)), !0 === r && this._$Em !== e && (this._$Eq ??= /* @__PURE__ */ new Set()).add(e));
	}
	async _$EP() {
		this.isUpdatePending = !0;
		try {
			await this._$ES;
		} catch (e) {
			Promise.reject(e);
		}
		let e = this.scheduleUpdate();
		return e != null && await e, !this.isUpdatePending;
	}
	scheduleUpdate() {
		return this.performUpdate();
	}
	performUpdate() {
		if (!this.isUpdatePending) return;
		if (!this.hasUpdated) {
			if (this.renderRoot ??= this.createRenderRoot(), this._$Ep) {
				for (let [e, t] of this._$Ep) this[e] = t;
				this._$Ep = void 0;
			}
			let e = this.constructor.elementProperties;
			if (e.size > 0) for (let [t, n] of e) {
				let { wrapped: e } = n, r = this[t];
				!0 !== e || this._$AL.has(t) || r === void 0 || this.C(t, void 0, n, r);
			}
		}
		let e = !1, t = this._$AL;
		try {
			e = this.shouldUpdate(t), e ? (this.willUpdate(t), this._$EO?.forEach((e) => e.hostUpdate?.()), this.update(t)) : this._$EM();
		} catch (t) {
			throw e = !1, this._$EM(), t;
		}
		e && this._$AE(t);
	}
	willUpdate(e) {}
	_$AE(e) {
		this._$EO?.forEach((e) => e.hostUpdated?.()), this.hasUpdated || (this.hasUpdated = !0, this.firstUpdated(e)), this.updated(e);
	}
	_$EM() {
		this._$AL = /* @__PURE__ */ new Map(), this.isUpdatePending = !1;
	}
	get updateComplete() {
		return this.getUpdateComplete();
	}
	getUpdateComplete() {
		return this._$ES;
	}
	shouldUpdate(e) {
		return !0;
	}
	update(e) {
		this._$Eq &&= this._$Eq.forEach((e) => this._$ET(e, this[e])), this._$EM();
	}
	updated(e) {}
	firstUpdated(e) {}
};
ae.elementStyles = [], ae.shadowRootOptions = { mode: "open" }, ae[_("elementProperties")] = /* @__PURE__ */ new Map(), ae[_("finalized")] = /* @__PURE__ */ new Map(), te?.({ ReactiveElement: ae }), (h.reactiveElementVersions ??= []).push("2.1.2");
// node_modules/lit-html/lit-html.js
var oe = globalThis, v = (e) => e, se = oe.trustedTypes, ce = se ? se.createPolicy("lit-html", { createHTML: (e) => e }) : void 0, le = "$lit$", y = `lit$${Math.random().toFixed(9).slice(2)}$`, ue = "?" + y, de = `<${ue}>`, fe = document, pe = () => fe.createComment(""), me = (e) => e === null || typeof e != "object" && typeof e != "function", he = Array.isArray, ge = (e) => he(e) || typeof e?.[Symbol.iterator] == "function", _e = "[ 	\n\f\r]", ve = /<(?:(!--|\/[^a-zA-Z])|(\/?[a-zA-Z][^>\s]*)|(\/?$))/g, ye = /-->/g, be = />/g, xe = RegExp(`>|${_e}(?:([^\\s"'>=/]+)(${_e}*=${_e}*(?:[^ \t\n\f\r"'\`<>=]|("|')|))|$)`, "g"), Se = /'/g, Ce = /"/g, we = /^(?:script|style|textarea|title)$/i, b = ((e) => (t, ...n) => ({
	_$litType$: e,
	strings: t,
	values: n
}))(1), Te = Symbol.for("lit-noChange"), x = Symbol.for("lit-nothing"), Ee = /* @__PURE__ */ new WeakMap(), De = fe.createTreeWalker(fe, 129);
function Oe(e, t) {
	if (!he(e) || !e.hasOwnProperty("raw")) throw Error("invalid template strings array");
	return ce === void 0 ? t : ce.createHTML(t);
}
var ke = (e, t) => {
	let n = e.length - 1, r = [], i, a = t === 2 ? "<svg>" : t === 3 ? "<math>" : "", o = ve;
	for (let t = 0; t < n; t++) {
		let n = e[t], s, c, l = -1, u = 0;
		for (; u < n.length && (o.lastIndex = u, c = o.exec(n), c !== null);) u = o.lastIndex, o === ve ? c[1] === "!--" ? o = ye : c[1] === void 0 ? c[2] === void 0 ? c[3] !== void 0 && (o = xe) : (we.test(c[2]) && (i = RegExp("</" + c[2], "g")), o = xe) : o = be : o === xe ? c[0] === ">" ? (o = i ?? ve, l = -1) : c[1] === void 0 ? l = -2 : (l = o.lastIndex - c[2].length, s = c[1], o = c[3] === void 0 ? xe : c[3] === "\"" ? Ce : Se) : o === Ce || o === Se ? o = xe : o === ye || o === be ? o = ve : (o = xe, i = void 0);
		let d = o === xe && e[t + 1].startsWith("/>") ? " " : "";
		a += o === ve ? n + de : l >= 0 ? (r.push(s), n.slice(0, l) + le + n.slice(l) + y + d) : n + y + (l === -2 ? t : d);
	}
	return [Oe(e, a + (e[n] || "<?>") + (t === 2 ? "</svg>" : t === 3 ? "</math>" : "")), r];
}, Ae = class e {
	constructor({ strings: t, _$litType$: n }, r) {
		let i;
		this.parts = [];
		let a = 0, o = 0, s = t.length - 1, c = this.parts, [l, u] = ke(t, n);
		if (this.el = e.createElement(l, r), De.currentNode = this.el.content, n === 2 || n === 3) {
			let e = this.el.content.firstChild;
			e.replaceWith(...e.childNodes);
		}
		for (; (i = De.nextNode()) !== null && c.length < s;) {
			if (i.nodeType === 1) {
				if (i.hasAttributes()) for (let e of i.getAttributeNames()) if (e.endsWith(le)) {
					let t = u[o++], n = i.getAttribute(e).split(y), r = /([.?@])?(.*)/.exec(t);
					c.push({
						type: 1,
						index: a,
						name: r[2],
						strings: n,
						ctor: r[1] === "." ? Fe : r[1] === "?" ? Ie : r[1] === "@" ? Le : Pe
					}), i.removeAttribute(e);
				} else e.startsWith(y) && (c.push({
					type: 6,
					index: a
				}), i.removeAttribute(e));
				if (we.test(i.tagName)) {
					let e = i.textContent.split(y), t = e.length - 1;
					if (t > 0) {
						i.textContent = se ? se.emptyScript : "";
						for (let n = 0; n < t; n++) i.append(e[n], pe()), De.nextNode(), c.push({
							type: 2,
							index: ++a
						});
						i.append(e[t], pe());
					}
				}
			} else if (i.nodeType === 8) {
				if (i.data === ue) c.push({
					type: 2,
					index: a
				});
				else {
					let e = -1;
					for (; (e = i.data.indexOf(y, e + 1)) !== -1;) c.push({
						type: 7,
						index: a
					}), e += y.length - 1;
				}
			}
			a++;
		}
	}
	static createElement(e, t) {
		let n = fe.createElement("template");
		return n.innerHTML = e, n;
	}
};
function je(e, t, n = e, r) {
	if (t === Te) return t;
	let i = r === void 0 ? n._$Cl : n._$Co?.[r], a = me(t) ? void 0 : t._$litDirective$;
	return i?.constructor !== a && (i?._$AO?.(!1), a === void 0 ? i = void 0 : (i = new a(e), i._$AT(e, n, r)), r === void 0 ? n._$Cl = i : (n._$Co ??= [])[r] = i), i !== void 0 && (t = je(e, i._$AS(e, t.values), i, r)), t;
}
var Me = class {
	constructor(e, t) {
		this._$AV = [], this._$AN = void 0, this._$AD = e, this._$AM = t;
	}
	get parentNode() {
		return this._$AM.parentNode;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	u(e) {
		let { el: { content: t }, parts: n } = this._$AD, r = (e?.creationScope ?? fe).importNode(t, !0);
		De.currentNode = r;
		let i = De.nextNode(), a = 0, o = 0, s = n[0];
		for (; s !== void 0;) {
			if (a === s.index) {
				let t;
				s.type === 2 ? t = new Ne(i, i.nextSibling, this, e) : s.type === 1 ? t = new s.ctor(i, s.name, s.strings, this, e) : s.type === 6 && (t = new Re(i, this, e)), this._$AV.push(t), s = n[++o];
			}
			a !== s?.index && (i = De.nextNode(), a++);
		}
		return De.currentNode = fe, r;
	}
	p(e) {
		let t = 0;
		for (let n of this._$AV) n !== void 0 && (n.strings === void 0 ? n._$AI(e[t]) : (n._$AI(e, n, t), t += n.strings.length - 2)), t++;
	}
}, Ne = class e {
	get _$AU() {
		return this._$AM?._$AU ?? this._$Cv;
	}
	constructor(e, t, n, r) {
		this.type = 2, this._$AH = x, this._$AN = void 0, this._$AA = e, this._$AB = t, this._$AM = n, this.options = r, this._$Cv = r?.isConnected ?? !0;
	}
	get parentNode() {
		let e = this._$AA.parentNode, t = this._$AM;
		return t !== void 0 && e?.nodeType === 11 && (e = t.parentNode), e;
	}
	get startNode() {
		return this._$AA;
	}
	get endNode() {
		return this._$AB;
	}
	_$AI(e, t = this) {
		e = je(this, e, t), me(e) ? e === x || e == null || e === "" ? (this._$AH !== x && this._$AR(), this._$AH = x) : e !== this._$AH && e !== Te && this._(e) : e._$litType$ === void 0 ? e.nodeType === void 0 ? ge(e) ? this.k(e) : this._(e) : this.T(e) : this.$(e);
	}
	O(e) {
		return this._$AA.parentNode.insertBefore(e, this._$AB);
	}
	T(e) {
		this._$AH !== e && (this._$AR(), this._$AH = this.O(e));
	}
	_(e) {
		this._$AH !== x && me(this._$AH) ? this._$AA.nextSibling.data = e : this.T(fe.createTextNode(e)), this._$AH = e;
	}
	$(e) {
		let { values: t, _$litType$: n } = e, r = typeof n == "number" ? this._$AC(e) : (n.el === void 0 && (n.el = Ae.createElement(Oe(n.h, n.h[0]), this.options)), n);
		if (this._$AH?._$AD === r) this._$AH.p(t);
		else {
			let e = new Me(r, this), n = e.u(this.options);
			e.p(t), this.T(n), this._$AH = e;
		}
	}
	_$AC(e) {
		let t = Ee.get(e.strings);
		return t === void 0 && Ee.set(e.strings, t = new Ae(e)), t;
	}
	k(t) {
		he(this._$AH) || (this._$AH = [], this._$AR());
		let n = this._$AH, r, i = 0;
		for (let a of t) i === n.length ? n.push(r = new e(this.O(pe()), this.O(pe()), this, this.options)) : r = n[i], r._$AI(a), i++;
		i < n.length && (this._$AR(r && r._$AB.nextSibling, i), n.length = i);
	}
	_$AR(e = this._$AA.nextSibling, t) {
		for (this._$AP?.(!1, !0, t); e !== this._$AB;) {
			let t = v(e).nextSibling;
			v(e).remove(), e = t;
		}
	}
	setConnected(e) {
		this._$AM === void 0 && (this._$Cv = e, this._$AP?.(e));
	}
}, Pe = class {
	get tagName() {
		return this.element.tagName;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	constructor(e, t, n, r, i) {
		this.type = 1, this._$AH = x, this._$AN = void 0, this.element = e, this.name = t, this._$AM = r, this.options = i, n.length > 2 || n[0] !== "" || n[1] !== "" ? (this._$AH = Array(n.length - 1).fill(/* @__PURE__ */ new String()), this.strings = n) : this._$AH = x;
	}
	_$AI(e, t = this, n, r) {
		let i = this.strings, a = !1;
		if (i === void 0) e = je(this, e, t, 0), a = !me(e) || e !== this._$AH && e !== Te, a && (this._$AH = e);
		else {
			let r = e, o, s;
			for (e = i[0], o = 0; o < i.length - 1; o++) s = je(this, r[n + o], t, o), s === Te && (s = this._$AH[o]), a ||= !me(s) || s !== this._$AH[o], s === x ? e = x : e !== x && (e += (s ?? "") + i[o + 1]), this._$AH[o] = s;
		}
		a && !r && this.j(e);
	}
	j(e) {
		e === x ? this.element.removeAttribute(this.name) : this.element.setAttribute(this.name, e ?? "");
	}
}, Fe = class extends Pe {
	constructor() {
		super(...arguments), this.type = 3;
	}
	j(e) {
		this.element[this.name] = e === x ? void 0 : e;
	}
}, Ie = class extends Pe {
	constructor() {
		super(...arguments), this.type = 4;
	}
	j(e) {
		this.element.toggleAttribute(this.name, !!e && e !== x);
	}
}, Le = class extends Pe {
	constructor(e, t, n, r, i) {
		super(e, t, n, r, i), this.type = 5;
	}
	_$AI(e, t = this) {
		if ((e = je(this, e, t, 0) ?? x) === Te) return;
		let n = this._$AH, r = e === x && n !== x || e.capture !== n.capture || e.once !== n.once || e.passive !== n.passive, i = e !== x && (n === x || r);
		r && this.element.removeEventListener(this.name, this, n), i && this.element.addEventListener(this.name, this, e), this._$AH = e;
	}
	handleEvent(e) {
		typeof this._$AH == "function" ? this._$AH.call(this.options?.host ?? this.element, e) : this._$AH.handleEvent(e);
	}
}, Re = class {
	constructor(e, t, n) {
		this.element = e, this.type = 6, this._$AN = void 0, this._$AM = t, this.options = n;
	}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AI(e) {
		je(this, e);
	}
}, ze = {
	M: le,
	P: y,
	A: ue,
	C: 1,
	L: ke,
	R: Me,
	D: ge,
	V: je,
	I: Ne,
	H: Pe,
	N: Ie,
	U: Le,
	B: Fe,
	F: Re
}, Be = oe.litHtmlPolyfillSupport;
Be?.(Ae, Ne), (oe.litHtmlVersions ??= []).push("3.3.3");
var Ve = (e, t, n) => {
	let r = n?.renderBefore ?? t, i = r._$litPart$;
	if (i === void 0) {
		let e = n?.renderBefore ?? null;
		r._$litPart$ = i = new Ne(t.insertBefore(pe(), e), e, void 0, n ?? {});
	}
	return i._$AI(e), i;
}, He = globalThis, S = class extends ae {
	constructor() {
		super(...arguments), this.renderOptions = { host: this }, this._$Do = void 0;
	}
	createRenderRoot() {
		let e = super.createRenderRoot();
		return this.renderOptions.renderBefore ??= e.firstChild, e;
	}
	update(e) {
		let t = this.render();
		this.hasUpdated || (this.renderOptions.isConnected = this.isConnected), super.update(e), this._$Do = Ve(t, this.renderRoot, this.renderOptions);
	}
	connectedCallback() {
		super.connectedCallback(), this._$Do?.setConnected(!0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._$Do?.setConnected(!1);
	}
	render() {
		return Te;
	}
};
S._$litElement$ = !0, S.finalized = !0, He.litElementHydrateSupport?.({ LitElement: S });
var Ue = He.litElementPolyfillSupport;
Ue?.({ LitElement: S }), (He.litElementVersions ??= []).push("4.2.2");
// node_modules/@lit/reactive-element/decorators/property.js
var We = {
	attribute: !0,
	type: String,
	converter: ne,
	reflect: !1,
	hasChanged: re
}, Ge = (e = We, t, n) => {
	let { kind: r, metadata: i } = n, a = globalThis.litPropertyMetadata.get(i);
	if (a === void 0 && globalThis.litPropertyMetadata.set(i, a = /* @__PURE__ */ new Map()), r === "setter" && ((e = Object.create(e)).wrapped = !0), a.set(n.name, e), r === "accessor") {
		let { name: r } = n;
		return {
			set(n) {
				let i = t.get.call(this);
				t.set.call(this, n), this.requestUpdate(r, i, e, !0, n);
			},
			init(t) {
				return t !== void 0 && this.C(r, void 0, e, t), t;
			}
		};
	}
	if (r === "setter") {
		let { name: r } = n;
		return function(n) {
			let i = this[r];
			t.call(this, n), this.requestUpdate(r, i, e, !0, n);
		};
	}
	throw Error("Unsupported decorator location: " + r);
};
function C(e) {
	return (t, n) => typeof n == "object" ? Ge(e, t, n) : ((e, t, n) => {
		let r = t.hasOwnProperty(n);
		return t.constructor.createProperty(n, e), r ? Object.getOwnPropertyDescriptor(t, n) : void 0;
	})(e, t, n);
}
// node_modules/@lit/reactive-element/decorators/state.js
function w(e) {
	return C({
		...e,
		state: !0,
		attribute: !1
	});
}
// node_modules/@lit/reactive-element/decorators/base.js
var Ke = (e, t, n) => (n.configurable = !0, n.enumerable = !0, Reflect.decorate && typeof t != "object" && Object.defineProperty(e, t, n), n);
// node_modules/@lit/reactive-element/decorators/query.js
function qe(e, t) {
	return (n, r, i) => {
		let a = (t) => t.renderRoot?.querySelector(e) ?? null;
		if (t) {
			let { get: e, set: t } = typeof r == "object" ? n : i ?? (() => {
				let e = Symbol();
				return {
					get() {
						return this[e];
					},
					set(t) {
						this[e] = t;
					}
				};
			})();
			return Ke(n, r, { get() {
				let n = e.call(this);
				return n === void 0 && (n = a(this), (n !== null || this.hasUpdated) && t.call(this, n)), n;
			} });
		}
		return Ke(n, r, { get() {
			return a(this);
		} });
	};
}
// src/api/actions.ts
var Je = "skelly_ultra", Ye = (e) => e ? {
	jaw_style: e.style,
	jaw_sensitivity: e.sensitivity
} : {};
async function Xe(e, t, n, r) {
	await e.callService(Je, t, {
		...n,
		...r
	}, void 0, !1, !1);
}
async function Ze(e, t, n, r) {
	return (await e.callService(Je, t, {
		...n,
		...r
	}, void 0, !1, !0)).response;
}
var Qe = (e, t, n) => Xe(e, "play_file", t, { file_index: n }), $e = (e, t, n) => Xe(e, "stop_file", t, { file_index: n }), et = (e, t) => Xe(e, "format_device", t, { confirm: !0 }), tt = (e, t, n) => Xe(e, "delete_file", t, { filename: n }), nt = (e, t, n, r) => Xe(e, "edit_file", t, {
	filename: n,
	...r
}), rt = (e, t, n) => Ze(e, "set_file_order", t, { ...n }), it = (e, t, n, r, i) => Ze(e, "send_file", t, {
	file_path: n,
	target_filename: r,
	...Ye(i)
}), at = (e, t, n, r) => Ze(e, "send_file_from_tts", t, {
	...n,
	...Ye(r)
}), ot = (e, t, n, r) => Xe(e, "send_jaw_data", t, {
	filename: n,
	...Ye(r)
}), st = (e, t, n) => Ze(e, "perform", t, {
	...n,
	mood: "none",
	movement: ["none"],
	wait_until_done: !1,
	live_mode_timeout: 60
}), ct = (e, t) => Xe(e, "cancel_file_transfer", t, {});
function T(e) {
	if (e && typeof e == "object" && "message" in e) {
		let t = e.message;
		if (typeof t == "string" && t) return t;
	}
	return typeof e == "string" && e ? e : "Unknown error";
}
// src/api/devices.ts
function lt(e) {
	return e.callWS({ type: "skelly_ultra/devices/list" });
}
// src/api/files.ts
function ut(e) {
	let t = /* @__PURE__ */ new Map();
	e.file_order.forEach((e, n) => {
		t.has(e) || t.set(e, n);
	});
	let n = [], r = [];
	for (let i of e.files) (t.has(i.file_index) ? n : r).push(i);
	return n.sort((e, n) => t.get(e.file_index) - t.get(n.file_index)), r.sort((e, t) => e.file_index - t.file_index), [...n.map((e, t) => ({
		file: e,
		position: t + 1
	})), ...r.map((e) => ({
		file: e,
		position: null
	}))];
}
function dt(e) {
	return e === null || !Number.isFinite(e) || e < 0 ? null : e < 1024 ? `${Math.round(e)} KB` : `${(e / 1024).toFixed(1)} MB`;
}
var ft = (e, t) => e.callWS({
	type: "skelly_ultra/files/list",
	...t,
	refresh: !0
}), pt = (e, t) => e.callWS({
	type: "skelly_ultra/files/list",
	...t
}), mt = [
	1,
	2,
	5,
	10
], ht = /* @__PURE__ */ new Set(["not_found", "unknown_command"]), gt = class {
	constructor(e) {
		this._host = e, this.status = "idle", this._target = {}, this._hostConnected = !1, this._generation = 0, this._retries = 0, this._onReady = () => {
			this._restart();
		}, this._onDisconnected = () => {
			this._unsubscribe = void 0, this._teardown(), this.status = "connecting", this._host.requestUpdate();
		}, e.addController(this);
	}
	setTarget(e, t) {
		let n = e?.connection;
		if (n === this._connection && _t(t, this._target)) return;
		let r = !_t(t, this._target);
		this._connection = n, this._target = { ...t }, r && (this.payload = void 0), this._restart();
	}
	hostConnected() {
		this._hostConnected = !0, this._restart();
	}
	hostDisconnected() {
		this._hostConnected = !1, this._teardown(), this._listen(void 0), this.status = "idle";
	}
	_listen(e) {
		e !== this._listening && (this._listening?.removeEventListener("ready", this._onReady), this._listening?.removeEventListener("disconnected", this._onDisconnected), this._listening = e, e?.addEventListener("ready", this._onReady), e?.addEventListener("disconnected", this._onDisconnected));
	}
	_restart() {
		this._teardown(), this._retries = 0, !this._hostConnected || !this._connection ? (this._listen(void 0), this.status = "idle", this._host.requestUpdate()) : (this._listen(this._connection), this._subscribe());
	}
	async _subscribe() {
		let e = this._connection;
		if (!e) return;
		let t = ++this._generation;
		if (this.status !== "reloading" && (this.status = "connecting"), this.error = void 0, this._host.requestUpdate(), e.connected) try {
			let n = await e.subscribeMessage((e) => {
				t === this._generation && this._onPayload(e);
			}, {
				type: "skelly_ultra/files/subscribe",
				...this._target
			}, { resubscribe: !1 });
			if (t !== this._generation) {
				vt(n);
				return;
			}
			this._unsubscribe = n;
		} catch (e) {
			if (t !== this._generation) return;
			if (e && typeof e == "object") {
				let { code: t, message: n } = e;
				this.error = n || t, this.status = t && ht.has(t) ? "reloading" : "error";
			} else this.error = void 0, this.status = "reloading";
			this.status === "reloading" && this._scheduleRetry(), this._host.requestUpdate();
		}
	}
	_onPayload(e) {
		this.payload = e, e.unloaded ? (this.status = "reloading", this._unsubscribe = void 0, this._teardown(), this._scheduleRetry()) : (this.status = "live", this.error = void 0, this._retries = 0), this._host.requestUpdate();
	}
	_scheduleRetry() {
		clearTimeout(this._retryTimer);
		let e = mt[Math.min(this._retries, mt.length - 1)];
		this._retries += 1, this._retryTimer = setTimeout(() => {
			this._retryTimer = void 0, this._subscribe();
		}, e * 1e3);
	}
	_teardown() {
		this._generation += 1, clearTimeout(this._retryTimer), this._retryTimer = void 0, this._unsubscribe &&= (vt(this._unsubscribe), void 0);
	}
};
function _t(e, t) {
	return e.device_id === t.device_id && e.entry_id === t.entry_id;
}
function vt(e) {
	e().catch(() => void 0);
}
// src/api/playback.ts
var yt = 5e3, bt = class {
	constructor(e, t) {
		this._host = e, this._notStarted = t, this.now = Date.now(), e.addController(this);
	}
	get playing() {
		return this._playing;
	}
	_set(e) {
		e !== this._playing && (this._playing = e, this._host.requestUpdate());
	}
	follow(e) {
		this._forgetEnded(e), this._followReports(e);
	}
	_forgetEnded(e) {
		let t = this._playing;
		t && e && e.entry_id === t.entry_id && (e.available && !e.unloaded && e.files.some((e) => e.file_index === t.file_index && e.name === t.name) || this._set(void 0));
	}
	_followReports(e) {
		if (!e) return;
		let t = e.available && !e.unloaded ? e.playback : null, n = `${e.entry_id}:${t?.report ?? ""}`;
		if (n === this._seen) return;
		let r = this._playing;
		if (t) {
			let i = e.files.find((e) => e.file_index === t.file_index);
			if (!i) return;
			this._seen = n, clearTimeout(this._confirmTimer), this._confirmTimer = void 0, this.now = Date.now();
			let a = t.duration * 1e3, o = a > 0 ? Math.min(t.started + (this.now - e.sent_at) + a, this.now + a) : void 0;
			if (o !== void 0 && o <= this.now) {
				r?.entry_id === e.entry_id && this._set(void 0);
				return;
			}
			this._set({
				entry_id: e.entry_id,
				file_index: i.file_index,
				name: i.name,
				report: t.report,
				endsAt: o
			});
		} else this._seen = n, r?.entry_id === e.entry_id && r.report !== void 0 && this._set(void 0);
	}
	get seen() {
		return this._seen;
	}
	started(e, t, n) {
		let r = this._playing;
		if (this._seen !== n && r?.entry_id === e && r.file_index === t.file_index && r.report !== void 0) return;
		let i = {
			entry_id: e,
			file_index: t.file_index,
			name: t.name
		};
		this._set(i), clearTimeout(this._confirmTimer), this._confirmTimer = setTimeout(() => {
			this._confirmTimer = void 0, this._playing === i && (this._set(void 0), this._notStarted(t.name));
		}, yt);
	}
	clear(e, t) {
		let n = this._playing;
		n?.entry_id === e && n.file_index === t && this._set(void 0);
	}
	drop(e) {
		this._playing === e && this._set(void 0);
	}
	playingIndex(e) {
		let t = this._playing;
		return t && t.entry_id === e.entry_id ? t.file_index : null;
	}
	remaining(e) {
		let t = this._playing;
		return !t || t.entry_id !== e.entry_id || t.endsAt === void 0 ? null : Math.max(0, Math.ceil((t.endsAt - this.now) / 1e3));
	}
	hostUpdated() {
		this._playing?.endsAt === void 0 ? this._stopCountdown() : this._countdownTimer === void 0 && (this._countdownTimer = setInterval(() => this._tick(), 1e3));
	}
	hostDisconnected() {
		clearTimeout(this._confirmTimer), this._confirmTimer = void 0, this._stopCountdown(), this._playing && this._playing.report === void 0 && (this._playing = void 0);
	}
	_tick() {
		this.now = Date.now(), this._host.requestUpdate();
		let e = this._playing?.endsAt;
		e !== void 0 && this.now >= e && this._set(void 0);
	}
	_stopCountdown() {
		clearInterval(this._countdownTimer), this._countdownTimer = void 0;
	}
}, xt = "skelly-ultra-panel", St = "skelly-ultra", Ct = "skelly-ultra-card", wt = "skelly-ultra-card-editor", Tt = "sk-file-table", Et = "sk-transfer-bar", Dt = "sk-upload-queue", Ot = "sk-confirm", kt = "sk-edit-dialog", At = "sk-add-file-dialog", jt = "sk-media-browser", Mt = "sk-transfer-settings", Nt = "sk-tts-form", Pt = "sk-skelly-files", Ft = "sk-live-controls", E = {
	panelTitle: "Skelly",
	openSidebar: "Open the sidebar",
	noDevices: "No Skelly is set up, or none is loaded right now.",
	loadingDevices: "Loading your Skellies…",
	devicesFailed: (e) => `Couldn't list your Skellies: ${e}`,
	skelliesShown: "Skellies to show",
	allSkellies: "All",
	noneChosen: "No Skelly is ticked. Tick one above to see its files.",
	skellyToast: (e, t) => `${e}: ${t}`,
	status: {
		idle: "Not connected",
		connecting: "Connecting…",
		live: "Live",
		reloading: "Integration reloading…",
		error: "Error"
	},
	unavailable: "The Skelly is not connected. These are the last known files; refresh once it's back.",
	reloadingNotice: "The integration is reloading. The files show again once it's back.",
	noDeviceId: "This Skelly has no device in Home Assistant, so its files can't be played or deleted here.",
	freeSpace: (e) => `${e} free`,
	freeSpaceUnknown: "Free space unknown",
	fileCount: (e) => e === 1 ? "1 file" : `${e} files`,
	refresh: "Refresh",
	refreshTitle: "Read the file list from the Skelly again",
	refreshFailed: (e) => `Couldn't refresh the files: ${e}`,
	details: "Details",
	detailsTitle: "Show the file index and cluster of each file",
	transferSending: (e) => e ? `Sending ${e}` : "Sending a file",
	transferCancel: "Cancel",
	transferCancelling: "Cancelling…",
	transferCancelFailed: (e) => `Couldn't cancel the transfer: ${e}`,
	transferBusy: "Files can't be played, edited, reordered or deleted until the transfer is done.",
	readingFiles: "Reading the Skelly's files…",
	readingBusy: "Files can't be played, edited, reordered or deleted until the Skelly's files have been read.",
	transferFailed: (e, t) => `Sending ${e ?? "the file"} failed${t ? `: ${t}` : "."}`,
	transferCancelled: (e) => `Sending ${e ?? "the file"} was cancelled.`,
	noFiles: "There are no files on the Skelly.",
	columnPosition: "#",
	columnName: "Name",
	columnMovement: "Movement",
	columnEye: "Eye",
	columnIndex: "Index",
	columnCluster: "Cluster",
	columnActions: "Actions",
	notInOrder: "Not in the play order",
	positionTitle: (e) => `Plays as number ${e}`,
	noMovement: "No movement",
	lightTitle: (e, t, n, r, i) => `${e}: ${t}, ${i ? "color cycle" : `RGB ${n.join(", ")}`}, brightness ${r}`,
	lightOff: (e) => `${e}: off`,
	lightSceneTitle: (e, t, n, r) => `${e}: ${t} scene, ${n}, brightness ${r}`,
	play: "Play",
	stop: "Stop",
	delete: "Delete",
	moreActions: "More actions",
	playing: "Playing",
	remaining: (e) => `${Math.floor(e / 60)}:${String(e % 60).padStart(2, "0")}`,
	stopRemaining: (e) => `Stop (${e} left)`,
	playNotStarted: (e) => `The Skelly didn't start playing ${e}. Try again.`,
	playFailed: (e, t) => `Couldn't play ${e}: ${t}`,
	stopFailed: (e, t) => `Couldn't stop ${e}: ${t}`,
	deleteFailed: (e, t) => `Couldn't delete ${e}: ${t}`,
	deleted: (e) => `Deleted ${e}`,
	format: "Format",
	formatTitle: "Erase every file on the Skelly",
	formatDialogTitle: "Format the Skelly?",
	formatMessage: (e) => `This erases every file on ${e}, the default sounds included, and can't be undone. The default sounds can't be saved first. Copies of your own clips in Home Assistant's upload folder are kept, so you can send them again.`,
	formatConfirm: "Erase everything",
	formatting: "Formatting the Skelly…",
	formatPlaying: "Stop the file that's playing before formatting",
	formatFailed: (e) => `Couldn't format the Skelly: ${e}`,
	formatted: "Formatted: the Skelly has no files now",
	edit: "Edit",
	columnEnabledTitle: "In the play order",
	enabledLabel: (e) => `Play ${e} in the play order`,
	enableTitle: "Add to the play order, at the end",
	disableTitle: "Take out of the play order",
	lastEnabled: "At least one file must stay in the play order",
	namelessFile: "A file without a name can't be put in the play order",
	namelessInOrder: "This file has no name, so the Skelly can't order it: any change to the play order takes it out",
	dragTitle: "Drag to change the play order",
	orderSaving: "Saving the play order…",
	orderFailed: (e) => `Couldn't change the play order: ${e}`,
	editTitle: (e) => `Edit ${e}`,
	editEye: "Eye icon",
	editAllTitle: "Everything moves; turns the single parts off",
	editBrightness: "Brightness",
	editColor: "Color",
	editEffect: "Effect",
	editSpeed: "Effect speed",
	speedSlower: "Slower",
	speedFaster: "Faster",
	speedTitle: "How fast the effect runs: strobe flashes, or pulse fades, faster to the right",
	editColorCycle: "Color cycle",
	editScene: "Light scene",
	editSceneNames: [
		"Custom",
		"Halloween",
		"Christmas"
	],
	editSceneTitles: [
		"Each light shows its own color",
		"Alternates orange and purple",
		"Alternates red and green"
	],
	editSceneHint: "The scene's colors replace the light's color. The effect sets how they change: Static switches, Strobe flashes, Pulse fades.",
	jawTitle: "Mouth movement",
	jawStyle: "Style",
	jawStyleNames: {
		syllables: "Syllables",
		app: "App (peaks)"
	},
	jawSensitivity: "Closes",
	jawFewer: "Less",
	jawMore: "More",
	jawSensitivityTitle: (e) => `Sensitivity ${e}`,
	jawSyllablesHint: "Opens on each syllable and closes between them. Less keeps the mouth open through short dips; more closes it more often.",
	jawAppHint: "The phone app's rule: on loud clips the mouth stays open through whole phrases.",
	jawApply: "Apply",
	jawApplying: "Applying…",
	jawApplyTitle: "Rebuild this file's mouth movement from its saved copy and send it to the Skelly",
	jawApplied: (e) => `Sent the mouth movement for ${e}`,
	jawLast: (e, t) => `Last sent from Home Assistant: ${e}, ${t}`,
	jawLastApp: "Last sent from Home Assistant: App (peaks)",
	jawNone: "Home Assistant hasn't sent mouth movement for this file yet.",
	jawNoCopy: "There's no saved copy of this file in My media → skelly_ultra, so its mouth movement can't be rebuilt. Upload it again from this panel to change it.",
	jawUnsupported: "This Skelly's firmware doesn't take mouth movement data.",
	jawFailed: (e) => `Couldn't send the mouth movement: ${e}`,
	editPreview: "Preview",
	editPreviewTitle: "Play the file with its saved settings",
	editNothing: "Nothing changed yet",
	editChanged: "This file's settings changed on the Skelly since you opened it.",
	editReload: "Use the new settings",
	editGone: "This file is no longer on the Skelly.",
	editDisconnected: "The Skelly is not connected, so changes can't be saved.",
	editWaiting: "Waiting for the Skelly's files…",
	editFailed: (e) => `Couldn't save: ${e}`,
	editFailedFor: (e, t) => `Couldn't save ${e}: ${t}`,
	save: "Save",
	saving: "Saving…",
	saved: (e) => `Saved ${e}`,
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
	ttsLoading: "Loading the text-to-speech engines…",
	ttsLoadFailed: (e) => `Couldn't list the text-to-speech engines: ${e}`,
	ttsNoEngines: "Home Assistant has no text-to-speech engine. Add one (e.g. Piper or Google Translate) under Settings › Devices & services.",
	ttsNoEntityEngines: "Home Assistant has no text-to-speech entity. Add one (e.g. Piper or Google Translate) under Settings › Devices & services.",
	ttsEngine: "Engine",
	ttsLanguage: "Language",
	ttsVoice: "Voice",
	ttsVoiceDefault: "Engine default",
	ttsMessage: "Message",
	ttsNoMessage: "Type a message to speak",
	ttsVoicesLoading: "Loading the voices…",
	ttsPreviewNoAudio: "the engine sent no audio. Check its setup, sign-in or quota in Home Assistant.",
	ttsAdvanced: "Advanced: extra TTS options",
	ttsOptionsHint: "Options the engine takes, in YAML, one \"key: value\" per line. The voice picked above is added as \"voice\".",
	ttsOptionsEditorLoading: "Loading Home Assistant's YAML editor…",
	ttsOptionsEditorMissing: "Home Assistant's YAML editor didn't load, so extra options can't be added. Reload the page to try again.",
	ttsCompactOptions: "The extra options set under the gear are used too.",
	ttsOptionsYaml: "The extra options aren't valid YAML",
	ttsOptionsMapping: "The extra options must be \"key: value\" lines",
	ttsPreview: "Preview",
	ttsPreviewing: "Speaking…",
	ttsPreviewTitle: "Listen here first (a separate text-to-speech request)",
	ttsPreviewNote: "A preview is a separate request to the engine, which counts against paid plans like ElevenLabs. Sending speaks the message again.",
	ttsPreviewFailed: (e) => `Couldn't preview: ${e}`,
	filenameLabel: "Name on the Skelly",
	filenameEmpty: "Enter a name",
	filenameSlash: "The name can't contain /",
	filenameLong: (e) => `The name can be at most ${e} characters long, .mp3 included`,
	filenameReplaces: "Will replace the existing file; its lights, eye and movement settings are kept.",
	uploadChoose: "Choose audio files, or drop them here",
	uploadChosen: (e, t) => `${e} (${t})`,
	batchChosen: (e) => `${e} files, sent one after another`,
	batchRemove: (e) => `Take ${e} off the list`,
	batchEmpty: "No files left on the list",
	batchDuplicate: "Another file on the list has this name",
	batchFix: "Fix the names marked on the list",
	batchReading: "Reading the files…",
	batchTooMany: (e, t) => `The Skelly would have ${e} files; it takes at most ${t}. Take some off the list, or delete files first.`,
	batchSpace: (e, t) => `The files need about ${e}; ${t} free.`,
	batchSpaceUnknown: (e) => e === 1 ? "One file's size couldn't be told, so it isn't counted." : `${e} files' sizes couldn't be told, so they aren't counted.`,
	batchNoSpace: (e, t) => `Not enough space on the Skelly: the files need about ${e}, and ${t} is free.`,
	sendMany: (e) => `Send ${e} files`,
	uploadType: "That isn't an audio file.",
	uploadName: "Home Assistant doesn't take file names with ~, .. or slashes. Rename the file first.",
	uploadRefused: "Home Assistant refused the file or its name.",
	uploadSize: (e) => `The file is larger than ${e}, the most Home Assistant takes.`,
	uploadNoFolder: "Home Assistant has no local media folder to upload to. Pick a file from the media library or enter a URL instead.",
	uploadSaved: "Uploaded files are kept in Media › My media › skelly_ultra, so you can send them again from the media library.",
	uploadNotAllowed: "Only administrators can upload files.",
	uploadTooLarge: "Home Assistant refused the file as too large.",
	uploadFailed: (e) => `Couldn't upload the file: ${e}`,
	uploading: "Uploading…",
	urlLabel: "Address of an audio file",
	urlInvalid: "Enter an address that starts with http:// or https://",
	mediaHome: "Media",
	mediaUp: "Back",
	mediaEmpty: "No folders or audio files here.",
	mediaLoading: "Loading…",
	mediaFailed: (e) => `Couldn't open the folder: ${e}`,
	mediaPick: "Pick an audio file",
	send: "Send",
	sendFailed: (e, t) => `Couldn't send ${e}: ${t}`,
	sent: (e) => `Sent ${e} to the Skelly`,
	playNow: "Play",
	queueSending: (e, t) => `Sending file ${e} of ${t}`,
	queueStarting: (e) => `Sending ${e} files`,
	queueStopping: "Stopping after the file being sent…",
	queueSent: (e, t) => `Sent ${e} of ${t} files`,
	queueFailedCount: (e) => `${e} failed`,
	queueCancelledCount: (e) => `${e} cancelled`,
	queueNote: "Keep this browser tab open until all files are sent; other pages of Home Assistant are fine.",
	queueCancel: "Cancel the rest",
	queueRetry: "Retry",
	queueRetryAll: "Retry all",
	queueDismiss: "Dismiss",
	queueStatus: {
		queued: "Waiting",
		preparing: "Uploading to Home Assistant…",
		uploading: "Sending…",
		done: "Sent",
		failed: "Failed",
		cancelled: "Cancelled"
	},
	queueReplaced: "replaced",
	queueOrderFailed: (e) => `Couldn't put the play order right after the batch: ${e}`,
	transferSettings: "Transfer settings",
	chunkOverride: "Override chunk size",
	chunkAuto: (e) => e === null ? "Automatic: set by the connection once the Skelly is connected" : `Automatic: ${e} bytes, set by the connection`,
	chunkUnit: "bytes",
	chunkSmall: (e) => `Chunks of ${e} bytes make transfers slow. An override of 250 is usually much faster; if transfers then fail, go lower.`,
	smallChunksNotice: (e) => `Files are sent in chunks of ${e} bytes, which makes transfers slow. You can override the chunk size under Add file › Transfer settings.`,
	delayOverride: "Override chunk delay",
	delayDefault: (e) => `Automatic: ${e} ms between chunks`,
	delayUnit: "ms",
	bitrateOverride: "Override bitrate",
	bitrateDefault: (e) => `Automatic: ${e}`,
	settingsNotApplied: "The Skelly didn't take the change. Check that it's connected.",
	settingsFailed: (e) => `Couldn't change the transfer settings: ${e}`,
	deleteTitle: "Delete file?",
	deleteMessage: (e) => `Delete ${e} from the Skelly? This can't be undone.`,
	cancel: "Cancel",
	liveControls: "Live controls",
	liveNone: "No live controls: the Skelly's eye icon, movement, light and volume entities are disabled in Home Assistant.",
	liveLights: "Lights",
	liveLightOn: "On",
	liveColorOff: "Color; picking one turns the light on",
	liveMove: "Move",
	liveMoveTitle: "Move the ticked parts once more",
	liveMoveNone: "Tick a part to move first",
	liveVolume: "Volume",
	liveFailed: (e) => `Couldn't change the Skelly: ${e}`,
	liveBusyTransfer: "A file is being sent to the Skelly; try again once it's done.",
	cardNoDevice: "Pick a Skelly in the card's settings.",
	cardUnknownDevice: "This Skelly isn't set up or loaded in Home Assistant right now.",
	cardOpenPanel: (e) => `Open ${e} in the Skelly panel`,
	cardSay: "Say something",
	cardMoreOptions: "Engine, language, voice and extra options",
	cardSayButton: "Say",
	cardSayTitle: "Speak the message through the Skelly in live mode",
	cardSaying: "Saying…",
	cardLiveConnecting: "Connecting live mode…",
	cardSayFailed: (e) => `Couldn't say it: ${e}`,
	cardSayBusy: "The Skelly is already saying something.",
	cardLive: "Live mode",
	cardLiveOn: "Live mode is on. Turn it off",
	cardLiveOff: "Live mode is off. Turn it on",
	cardLiveWait: "Live mode is connecting. Turn it off",
	cardLiveNotConnected: "Live mode didn't connect. The Home Assistant log says why.",
	cardLiveFailed: (e) => `Couldn't switch live mode: ${e}`,
	cardLiveOffHint: "Live mode is off. Say turns it on first.",
	cardLiveMissing: "Say needs live mode. Enable the Skelly's Live Mode Speaker and Live Mode entities in Home Assistant.",
	cardNotConnected: "The Skelly is not connected",
	cardUnavailable: "The Skelly is not connected. These are the last known files.",
	cardNoFiles: "No files in the play order.",
	cardManage: "Manage files",
	cardBusyTransfer: "A file is being sent to the Skelly",
	cardBusyReading: "Reading the Skelly's files…",
	editorDevice: "Skelly",
	editorTtsEntity: "Text-to-speech engine",
	editorTtsEntityHelper: "A TTS entity. Leave empty to use the last one used.",
	editorShowTts: "Show the text-to-speech box",
	editorShowFiles: "Show files",
	editorMaxFiles: "Files to show",
	editorShowLive: "Show the live controls (eye icon, movement, lights, volume)",
	cardName: "Skelly Ultra",
	cardDescription: "Shows a Skelly's status, says text through it and plays its files."
}, D = o`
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

	/* "Slower" and "Faster" at the ends of an effect speed slider */
	.speed-end {
		font-size: 12px;
		white-space: nowrap;
	}
`, It = o`min(
	var(--ha-dialog-width-lg, 1024px),
	var(--ha-dialog-width-full, 95vw)
)`;
// src/toast.ts
function Lt(e, t, n, r) {
	(e.isConnected ? e : document.querySelector("home-assistant") ?? e).dispatchEvent(new CustomEvent("hass-notification", {
		detail: {
			message: t,
			...n ? { action: n } : {},
			...r ? { duration: r } : {}
		},
		bubbles: !0,
		composed: !0
	}));
}
function Rt(e) {
	history.pushState(null, "", e), window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: !1 } }));
}
// \0@oxc-project+runtime@0.156.0/helpers/esm/decorate.js
function O(e, t, n, r) {
	var i = arguments.length, a = i < 3 ? t : r === null ? r = Object.getOwnPropertyDescriptor(t, n) : r, o;
	if (typeof Reflect == "object" && typeof Reflect.decorate == "function") a = Reflect.decorate(e, t, n, r);
	else for (var s = e.length - 1; s >= 0; s--) (o = e[s]) && (a = (i < 3 ? o(a) : i > 3 ? o(t, n, a) : o(t, n)) || a);
	return i > 3 && a && Object.defineProperty(t, n, a), a;
}
function zt(e) {
	return {
		...e,
		device_id: e.device_id ?? void 0,
		tts_entity: e.tts_entity ?? void 0,
		show_tts: e.show_tts ?? !0,
		show_files: e.show_files ?? !0,
		show_live: e.show_live ?? !0,
		max_files: e.max_files ?? 5
	};
}
function Bt(e) {
	let t = (t) => e[t] === void 0 || e[t] === null, n = (n) => t(n) || typeof e[n] == "string", r = (n) => t(n) || typeof e[n] == "boolean";
	if (!n("device_id")) return "device_id must be text";
	if (!n("tts_entity")) return "tts_entity must be text";
	if (!r("show_tts") || !r("show_files") || !r("show_live")) return "show_tts, show_files and show_live must be true or false";
	let i = e.max_files;
	if (!t("max_files") && (!Number.isInteger(i) || i < 1 || i > 20)) return "max_files must be a whole number from 1 to 20";
}
var Vt = "skelly_ultra.card.live_open.";
function Ht(e) {
	try {
		return localStorage.getItem(Vt + e) === "1";
	} catch {
		return !1;
	}
}
var Ut = 2e3, Wt = 3e4, Gt = class extends S {
	constructor(...e) {
		super(...e), this.preview = !1, this._ttsExpanded = !1, this._cancelling = !1, this._knownAt = 0, this._files = new gt(this), this._playback = new bt(this, (e) => Lt(this, E.playNotStarted(e)));
	}
	static async getStubConfig(e) {
		try {
			let t = (await lt(e)).find((e) => e.device_id);
			return t?.device_id ? { device_id: t.device_id } : {};
		} catch {
			return {};
		}
	}
	static getConfigElement() {
		return document.createElement(wt);
	}
	setConfig(e) {
		if (!e || typeof e != "object") throw Error("Invalid configuration");
		let t = Bt(e);
		if (t) throw Error(t);
		this._config = e;
	}
	getCardSize() {
		if (!this._config) return 1;
		let e = zt(this._config);
		return 1 + (e.show_tts ? 3 : 0) + +!!e.show_live + (e.show_files ? Math.ceil(e.max_files / 2) + 1 : 0);
	}
	getGridOptions() {
		return {
			columns: 12,
			min_columns: 6
		};
	}
	willUpdate() {
		let e = this._config?.device_id ?? void 0;
		this._files.setTarget(e ? this.hass : void 0, e ? { device_id: e } : {}), this._playback.follow(this._files.payload), this._files.status === "live" ? (this._known = !0, this._knownFor = e, this._knownAt = Date.now()) : e && this.hass && (this._knownFor !== e || Date.now() - this._knownAt > Wt) && this._checkKnown(this.hass, e), this._config && e && zt(this._config).show_tts !== !1 || (this._tts = void 0);
	}
	async _checkKnown(e, t) {
		this._knownFor !== t && (this._known = void 0), this._knownFor = t, this._knownAt = Date.now();
		try {
			let n = await lt(e);
			this._knownFor === t && this._files.status !== "live" && (this._known = n.some((e) => e.device_id === t));
		} catch {}
	}
	static {
		this.styles = [D, o`
			ha-card {
				height: 100%;
				box-sizing: border-box;
				padding: 16px;
			}

			.header {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 4px 8px;
			}

			.name {
				font-size: 18px;
				font-weight: 500;
				color: var(--primary-text-color);
				text-decoration: none;
				min-width: 0;
				overflow: hidden;
				text-overflow: ellipsis;
				white-space: nowrap;
			}

			a.name {
				color: var(--primary-color);
			}

			a.name:hover,
			a.name:focus-visible {
				text-decoration: underline;
			}

			.spacer {
				flex: 1;
			}

			.dot {
				flex: none;
				width: 10px;
				height: 10px;
				border-radius: 50%;
				background: var(--disabled-text-color, #999);
			}

			.dot.live {
				background: var(--success-color, #4caf50);
			}

			.dot.unavailable,
			.dot.reloading {
				background: var(--warning-color, #ffa600);
			}

			.dot.error {
				background: var(--error-color, #db4437);
			}

			.secondary,
			.hint {
				font-size: 14px;
			}

			.notice {
				margin: 12px 0 0;
				font-size: 14px;
				color: var(--secondary-text-color);
			}

			.notice.warning {
				color: var(--warning-color, #ffa600);
			}

			.notice.error {
				color: var(--error-color, #db4437);
			}

			section {
				margin-top: 16px;
			}

			.section-head {
				display: flex;
				align-items: center;
				justify-content: space-between;
				gap: 8px;
				font-weight: 500;
			}

			.hint {
				margin: 4px 0 0;
				font-size: 12px;
				color: var(--secondary-text-color);
			}

			.buttons {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				justify-content: flex-end;
				gap: 8px;
				margin-top: 8px;
			}

			.buttons .reason {
				flex: 1 1 100%;
				margin: 0;
				text-align: right;
			}

			button {
				font: inherit;
				font-size: 14px;
				font-weight: 500;
				border-radius: 4px;
				padding: 6px 12px;
				cursor: pointer;
				color: var(--primary-color);
				background: transparent;
				border: 1px solid var(--divider-color);
			}

			button.primary {
				color: var(--text-primary-color, #fff);
				background: var(--primary-color);
				border-color: var(--primary-color);
			}

			button:disabled {
				cursor: default;
				color: var(--disabled-text-color, #999);
				background: transparent;
				border-color: var(--divider-color);
			}

			button.icon {
				display: inline-flex;
				align-items: center;
				justify-content: center;
				padding: 4px;
				border: none;
				border-radius: 50%;
				color: var(--secondary-text-color);
			}

			button.live {
				display: inline-flex;
				align-items: center;
				gap: 6px;
				padding: 2px 10px;
				border-radius: 16px;
				font-size: 13px;
				color: var(--secondary-text-color);
			}

			button.live[aria-checked="true"] {
				color: var(--primary-color);
				border-color: var(--primary-color);
			}

			button.live .dot {
				width: 8px;
				height: 8px;
			}

			button.icon[aria-expanded="true"] {
				color: var(--primary-color);
			}

			button.icon.play {
				color: var(--primary-color);
			}

			button.icon:disabled {
				color: var(--disabled-text-color, #999);
			}

			ul {
				list-style: none;
				margin: 8px 0 0;
				padding: 0;
			}

			li {
				display: flex;
				align-items: center;
				gap: 8px;
				min-height: 40px;
				border-top: 1px solid var(--divider-color);
			}

			li:first-child {
				border-top: none;
			}

			li .position {
				flex: none;
				min-width: 1.5em;
				text-align: right;
				color: var(--secondary-text-color);
			}

			li .file {
				flex: 1;
				min-width: 0;
				overflow: hidden;
				text-overflow: ellipsis;
				white-space: nowrap;
			}

			li.playing .file {
				color: var(--primary-color);
				font-weight: 500;
			}

			.num {
				font-variant-numeric: tabular-nums;
			}

			.remaining {
				font-size: 13px;
				color: var(--primary-color);
			}

			.manage {
				display: inline-block;
				margin-top: 8px;
				font-size: 14px;
			}
		`];
	}
	render() {
		let e = this._config;
		return e ? b`<ha-card>${this._renderContent(zt(e))}</ha-card>` : x;
	}
	_renderContent(e) {
		if (!e.device_id) return b`<div class="header">
					<span class="name">${E.cardName}</span>
				</div>
				<p class="notice">${E.cardNoDevice}</p>`;
		let { status: t, error: n } = this._files, r = this._files.payload, i = t === "live" && r !== void 0, a = i && r.available, o = r?.transfer.in_progress === !0, s = i && r.refreshing;
		return b`
			${this._renderHeader(e.device_id, r)}
			${t === "error" ? b`<p class="notice error" role="alert">
							${n ?? E.status.error}
						</p>` : t === "reloading" ? b`<p class="notice warning">
								${this._known === !1 ? E.cardUnknownDevice : E.reloadingNotice}
							</p>` : i && !r.available ? b`<p class="notice warning">${E.cardUnavailable}</p>` : x}
			${r ? b`<sk-transfer-bar
							.transfer=${r.transfer}
							?cancelling=${this._cancelling}
							?disabled=${!a}
							@sk-cancel=${this._cancelTransfer}
						></sk-transfer-bar>` : x}
			${e.show_tts ? this._renderTts(e, r, a, o, s) : x}
			${e.show_live && r ? this._renderLive(e.device_id, r, a, o) : x}
			${e.show_files && r ? this._renderFiles(e, r, a, o, s) : x}
		`;
	}
	_renderHeader(e, t) {
		let { status: n } = this._files, r = n === "live" && t !== void 0, i = t?.name ?? E.cardName, a = t ? dt(t.capacity.free_kb) : null, o = r && t.available, s = r && !t.available ? "unavailable" : n, c = r && !t.available ? E.status.idle : E.status[n], l = this._panelHref(e);
		return b`<div class="header">
			<span class="dot ${s}" aria-hidden="true"></span>
			${l ? b`<a
							class="name"
							href=${l}
							title=${E.cardOpenPanel(i)}
							@click=${(e) => this._openPanel(e, l)}
							>${i}</a
						>` : b`<span class="name">${i}</span>`}
			<span class="secondary">${c}</span>
			<span class="spacer"></span>
			${o ? b`<span class="secondary">
							${a ? E.freeSpace(a) : E.freeSpaceUnknown}
						</span>` : x}
		</div>`;
	}
	_liveMode(e) {
		let t = this.hass?.states ?? {}, n = e?.live_mode?.speaker_entity, r = e?.live_mode?.switch_entity, i = n ? t[n] : void 0, a = r ? t[r] : void 0;
		return !i || !a ? "missing" : i.state !== "unavailable" && i.state !== "unknown" ? "on" : a.state === "on" ? "connecting" : "off";
	}
	_sayBlocked(e, t, n, r) {
		let i = this._files.status;
		return i === "live" ? e ? r === "missing" ? E.cardLiveMissing : t && r !== "on" ? E.cardBusyTransfer : n && r !== "on" ? E.cardBusyReading : this._tts ? this._tts.problem : E.ttsLoading : E.cardNotConnected : i === "reloading" || i === "error" ? E.status[i] : E.status.connecting;
	}
	_renderTts(e, t, n, r, i) {
		let a = this.hass?.user?.is_admin === !0, o = a && this._ttsExpanded, s = this._liveSwitching?.deviceId === e.device_id ? this._liveSwitching : void 0, c = this._saying?.deviceId === e.device_id, l = this._liveMode(t);
		l === "off" && s?.on && (l = "connecting");
		let u = this._sayBlocked(n, r, i, l), d = u !== void 0 && (this._tts ? u === this._tts.problem && this._tts.problemShown === !0 : u === E.ttsLoading), f = u === void 0 && l === "off" && !c ? E.cardLiveOffHint : void 0, p = u !== void 0 && !d ? "say-reason" : f === void 0 ? void 0 : "say-hint";
		return b`<section class="tts">
			<div class="section-head">
				<span>${E.cardSay}</span>
				<span class="spacer"></span>
				${l === "missing" ? x : this._renderLiveToggle(l, !n || s !== void 0 || c)}
				${a ? b`<button
								class="icon more"
								title=${E.cardMoreOptions}
								aria-label=${E.cardMoreOptions}
								aria-expanded=${o ? "true" : "false"}
								aria-controls="tts-form"
								@click=${this._toggleTts}
							>
								<ha-icon icon="mdi:cog"></ha-icon>
							</button>` : x}
			</div>
			<sk-tts-form
				id="tts-form"
				.hass=${this.hass}
				.preferredEngine=${e.tts_entity}
				active
				entities-only
				?compact=${!o}
				?disabled=${c}
				@sk-tts-change=${this._onTtsChange}
			></sk-tts-form>
			<div class="buttons">
				${u === void 0 ? f === void 0 ? x : b`<p class="hint reason" id="say-hint">${f}</p>` : d ? x : b`<p class="hint reason" id="say-reason">${u}</p>`}
				<button
					class="say primary"
					title=${E.cardSayTitle}
					aria-describedby=${p ?? x}
					?disabled=${u !== void 0 || c || s !== void 0}
					@click=${this._say}
				>
					${c ? l === "on" ? E.cardSaying : E.cardLiveConnecting : E.cardSayButton}
				</button>
			</div>
		</section>`;
	}
	_renderLiveToggle(e, t) {
		let n = e !== "off", r = e === "on" ? E.cardLiveOn : e === "connecting" ? E.cardLiveWait : E.cardLiveOff;
		return b`<button
			class="live ${e}"
			role="switch"
			aria-checked=${n ? "true" : "false"}
			title=${r}
			aria-label=${E.cardLive}
			aria-busy=${e === "connecting" ? "true" : "false"}
			?disabled=${t}
			@click=${() => this._switchLive(!n)}
		>
			<span class="dot ${e === "on" ? "live" : e === "connecting" ? "reloading" : ""}" aria-hidden="true"></span>
			${E.cardLive}
		</button>`;
	}
	_renderLive(e, t, n, r) {
		let i = this._liveOpen?.deviceId === e ? this._liveOpen.open : Ht(e);
		return b`<section class="live-controls">
			<sk-live-controls
				.hass=${this.hass}
				.profile=${t.device_profile}
				.controls=${t.live_controls}
				?open=${i}
				narrow
				.disabledReason=${n ? r ? E.liveBusyTransfer : void 0 : E.cardNotConnected}
				@sk-live-open=${(t) => this._onLiveOpen(e, t.detail.open)}
			></sk-live-controls>
		</section>`;
	}
	_onLiveOpen(e, t) {
		this._liveOpen = {
			deviceId: e,
			open: t
		};
		try {
			t ? localStorage.setItem(Vt + e, "1") : localStorage.removeItem(Vt + e);
		} catch {}
	}
	_renderFiles(e, t, n, r, i) {
		let a = ut(t).filter((e) => e.position !== null).slice(0, e.max_files), o = this._playback.playingIndex(t), s = this._playback.remaining(t), c = e.device_id ? this._panelHref(e.device_id) : void 0;
		return b`<section class="files">
			${a.length ? b`<ul>
							${a.map(({ file: e, position: t }) => {
			let a = e.file_index === o, c = a && s !== null ? E.remaining(s) : void 0, l = a ? E.stop : E.play;
			return b`<li class=${a ? "playing" : ""}>
									<span class="position num">${t}</span>
									<span class="file" title=${e.name}>${e.name}</span>
									${c === void 0 ? x : b`<span class="remaining num" aria-hidden="true">${c}</span>`}
									<button
										class="icon ${a ? "stop" : "play"}"
										title=${a && c !== void 0 ? E.stopRemaining(c) : l}
										aria-label=${`${l} ${e.name}`}
										?disabled=${this._busyFile !== void 0 || !n || !a && (r || i)}
										@click=${() => a ? this._stop(e) : this._play(e)}
									>
										<ha-icon icon=${a ? "mdi:stop" : "mdi:play"}></ha-icon>
									</button>
								</li>`;
		})}
						</ul>` : b`<p class="notice">${E.cardNoFiles}</p>`}
			${c ? b`<a
							class="manage"
							href=${c}
							@click=${(e) => this._openPanel(e, c)}
							>${E.cardManage} <span aria-hidden="true">→</span></a
						>` : x}
		</section>`;
	}
	_panelHref(e) {
		return !this.preview && this.hass?.panels?.["skelly-ultra"] ? `/${St}?device=${encodeURIComponent(e)}` : void 0;
	}
	_openPanel(e, t) {
		e.button !== 0 || e.ctrlKey || e.metaKey || e.shiftKey || e.altKey || (e.preventDefault(), Rt(t));
	}
	get _target() {
		let e = this._config?.device_id ?? void 0;
		return e ? { device_id: e } : void 0;
	}
	get _ttsForm() {
		return this.renderRoot.querySelector("sk-tts-form");
	}
	_toggleTts() {
		this._ttsExpanded = !this._ttsExpanded;
	}
	_onTtsChange(e) {
		this._tts = e.detail;
	}
	async _say() {
		let e = this.hass, t = this._target, n = this._ttsForm, r = n?.speech;
		if (!e || !t || !r || this._saying?.deviceId === t.device_id) return;
		let i = { deviceId: t.device_id };
		this._saying = i;
		let a = () => this._target?.device_id === t.device_id;
		try {
			let n = await st(e, t, r);
			if (n?.status === "busy" && a() && Lt(this, E.cardSayBusy), n?.status === "busy") return;
		} catch (e) {
			a() && Lt(this, E.cardSayFailed(T(e)));
			return;
		} finally {
			this._saying === i && (this._saying = void 0);
		}
		a() && n?.clearMessage();
	}
	async _switchLive(e) {
		let t = this.hass, n = this._config?.device_id ?? void 0, r = this._files.payload?.live_mode?.switch_entity;
		if (!t || !n || !r || this._liveSwitching?.deviceId === n) return;
		let i = {
			deviceId: n,
			on: e
		};
		this._liveSwitching = i;
		let a = () => this._config?.device_id === n;
		try {
			await t.callService("switch", e ? "turn_on" : "turn_off", { entity_id: r }, void 0, !1, !1), e && !await this._liveConnected() && a() && Lt(this, E.cardLiveNotConnected);
		} catch (e) {
			a() && Lt(this, E.cardLiveFailed(T(e)));
		} finally {
			this._liveSwitching === i && (this._liveSwitching = void 0);
		}
	}
	async _liveConnected() {
		let e = Date.now() + Ut;
		for (; this._liveMode(this._files.payload) !== "on";) {
			if (Date.now() >= e || !this.isConnected) return !1;
			await new Promise((e) => setTimeout(e, 100));
		}
		return !0;
	}
	async _play(e) {
		let t = this.hass, n = this._target, r = this._files.payload?.entry_id;
		if (!t || !n || !r || this._busyFile !== void 0) return;
		let i = this._playback.seen;
		this._busyFile = e.file_index;
		try {
			await Qe(t, n, e.file_index);
		} catch (t) {
			Lt(this, E.playFailed(e.name, T(t)));
			return;
		} finally {
			this._busyFile = void 0;
		}
		this.isConnected && this._files.payload?.entry_id === r && this._playback.started(r, e, i);
	}
	async _stop(e) {
		let t = this.hass, n = this._target, r = this._files.payload?.entry_id;
		if (t && n && r && this._busyFile === void 0) {
			this._busyFile = e.file_index;
			try {
				await $e(t, n, e.file_index), this._playback.clear(r, e.file_index);
			} catch (t) {
				Lt(this, E.stopFailed(e.name, T(t)));
			} finally {
				this._busyFile = void 0;
			}
		}
	}
	async _cancelTransfer() {
		let e = this.hass, t = this._target;
		if (e && t && !this._cancelling) {
			this._cancelling = !0;
			try {
				await ct(e, t);
			} catch (e) {
				Lt(this, E.transferCancelFailed(T(e)));
			} finally {
				this._cancelling = !1;
			}
		}
	}
};
O([C({ attribute: !1 })], Gt.prototype, "hass", void 0), O([C({ type: Boolean })], Gt.prototype, "preview", void 0), O([w()], Gt.prototype, "_config", void 0), O([w()], Gt.prototype, "_tts", void 0), O([w()], Gt.prototype, "_ttsExpanded", void 0), O([w()], Gt.prototype, "_saying", void 0), O([w()], Gt.prototype, "_liveSwitching", void 0), O([w()], Gt.prototype, "_cancelling", void 0), O([w()], Gt.prototype, "_busyFile", void 0), O([w()], Gt.prototype, "_known", void 0), O([w()], Gt.prototype, "_liveOpen", void 0);
var Kt = {
	type: Ct,
	name: E.cardName,
	description: E.cardDescription,
	preview: !0,
	documentationURL: "https://github.com/martinecker/SkellyUltra"
}, qt = [
	{
		name: "device_id",
		required: !0,
		selector: { device: { integration: "skelly_ultra" } }
	},
	{
		name: "tts_entity",
		selector: { entity: { domain: "tts" } }
	},
	{
		name: "show_tts",
		selector: { boolean: {} }
	},
	{
		name: "show_live",
		selector: { boolean: {} }
	},
	{
		name: "show_files",
		selector: { boolean: {} }
	},
	{
		name: "max_files",
		selector: { number: {
			min: 1,
			max: 20,
			mode: "box"
		} }
	}
], Jt = {
	device_id: E.editorDevice,
	tts_entity: E.editorTtsEntity,
	show_tts: E.editorShowTts,
	show_live: E.editorShowLive,
	show_files: E.editorShowFiles,
	max_files: E.editorMaxFiles
}, Yt = { tts_entity: E.editorTtsEntityHelper }, Xt = {
	show_tts: !0,
	show_live: !0,
	show_files: !0,
	max_files: 5
}, Zt = class extends S {
	setConfig(e) {
		let t = Bt(e);
		if (t) throw Error(t);
		this._config = e;
	}
	render() {
		return !this.hass || !this._config ? x : b`<ha-form
			.hass=${this.hass}
			.data=${{
			...Xt,
			...this._config
		}}
			.schema=${qt}
			.computeLabel=${(e) => Jt[e.name] ?? e.name}
			.computeHelper=${(e) => Yt[e.name]}
			@value-changed=${this._onChange}
		></ha-form>`;
	}
	_onChange(e) {
		e.stopPropagation();
		let t = {
			type: this._config?.type,
			...e.detail.value
		};
		for (let [e, n] of Object.entries(t)) (n == null || n === "" || Xt[e] === n) && delete t[e];
		this._config = t, this.dispatchEvent(new CustomEvent("config-changed", {
			detail: { config: t },
			bubbles: !0,
			composed: !0
		}));
	}
};
O([C({ attribute: !1 })], Zt.prototype, "hass", void 0), O([w()], Zt.prototype, "_config", void 0);
// node_modules/lit-html/directive.js
var Qt = {
	ATTRIBUTE: 1,
	CHILD: 2,
	PROPERTY: 3,
	BOOLEAN_ATTRIBUTE: 4,
	EVENT: 5,
	ELEMENT: 6
}, $t = (e) => (...t) => ({
	_$litDirective$: e,
	values: t
}), en = class {
	constructor(e) {}
	get _$AU() {
		return this._$AM._$AU;
	}
	_$AT(e, t, n) {
		this._$Ct = e, this._$AM = t, this._$Ci = n;
	}
	_$AS(e, t) {
		return this.update(e, t);
	}
	update(e, t) {
		return this.render(...t);
	}
}, { I: tn } = ze, nn = (e) => e, rn = (e) => e.strings === void 0, an = () => document.createComment(""), on = (e, t, n) => {
	let r = e._$AA.parentNode, i = t === void 0 ? e._$AB : t._$AA;
	if (n === void 0) n = new tn(r.insertBefore(an(), i), r.insertBefore(an(), i), e, e.options);
	else {
		let t = n._$AB.nextSibling, a = n._$AM, o = a !== e;
		if (o) {
			let t;
			n._$AQ?.(e), n._$AM = e, n._$AP !== void 0 && (t = e._$AU) !== a._$AU && n._$AP(t);
		}
		if (t !== i || o) {
			let e = n._$AA;
			for (; e !== t;) {
				let t = nn(e).nextSibling;
				nn(r).insertBefore(e, i), e = t;
			}
		}
	}
	return n;
}, sn = (e, t, n = e) => (e._$AI(t, n), e), cn = {}, ln = (e, t = cn) => e._$AH = t, un = (e) => e._$AH, dn = (e) => {
	e._$AR(), e._$AA.remove();
}, k = $t(class extends en {
	constructor(e) {
		if (super(e), e.type !== Qt.PROPERTY && e.type !== Qt.ATTRIBUTE && e.type !== Qt.BOOLEAN_ATTRIBUTE) throw Error("The `live` directive is not allowed on child or event bindings");
		if (!rn(e)) throw Error("`live` bindings can only contain a single expression");
	}
	render(e) {
		return e;
	}
	update(e, [t]) {
		if (t === Te || t === x) return t;
		let n = e.element, r = e.name;
		if (e.type === Qt.PROPERTY) {
			if (t === n[r]) return Te;
		} else if (e.type === Qt.BOOLEAN_ATTRIBUTE) {
			if (!!t === n.hasAttribute(r)) return Te;
		} else if (e.type === Qt.ATTRIBUTE && n.getAttribute(r) === t + "") return Te;
		return ln(e), t;
	}
}), fn = ".mp3", pn = (e) => `${e}${fn}`, mn = (e) => [...e].length;
function hn(e, t) {
	if (!e.trim()) return "empty";
	if (e.includes("/")) return "slash";
	if (mn(pn(e)) > t) return "long";
}
function gn(e, t) {
	let n = e.split(/[/\\]/).pop() ?? "", r = n.lastIndexOf(".");
	return [...(r > 0 ? n.slice(0, r) : n).trim()].slice(0, Math.max(0, t - 4)).join("").trim();
}
function _n(e) {
	try {
		let t = new URL(e).pathname.split("/").filter(Boolean).at(-1) ?? "";
		try {
			return decodeURIComponent(t);
		} catch {
			return t;
		}
	} catch {
		return "";
	}
}
function vn(e) {
	try {
		let t = new URL(e.trim());
		return (t.protocol === "http:" || t.protocol === "https:") && t.host ? t.href : void 0;
	} catch {
		return;
	}
}
var yn = (e) => vn(e) !== void 0, bn = 10485760, xn = "/api/media_source/local_source/upload", Sn = [
	"tts",
	"camera",
	"image",
	"image_upload",
	"ai_task",
	"radio_browser"
], Cn = (e) => Sn.some((t) => e === `media-source://${t}` || e.startsWith(`media-source://${t}/`)), wn = /* @__PURE__ */ new Set([
	"music",
	"podcast",
	"audio"
]), Tn = (e, t) => e.callWS({
	type: "media_source/browse_media",
	...t ? { media_content_id: t } : {}
});
function En(e) {
	return e.can_play && (wn.has(e.media_class) || e.media_content_type.startsWith("audio/"));
}
function Dn(e) {
	let t = (e.children ?? []).filter((e) => !Cn(e.media_content_id) && (e.can_expand || En(e)));
	return [...t.filter((e) => e.can_expand), ...t.filter((e) => !e.can_expand)];
}
var On = /~|\.\.|\/|\\/;
function kn(e) {
	if (!e.type.startsWith("audio/")) return "type";
	if (e.size > 10485760) return "size";
	if (On.test(e.name)) return "name";
}
var An = class extends Error {
	constructor(e) {
		super(`HTTP ${e}`), this.status = e;
	}
};
async function jn(e, t, n, r) {
	let i = new FormData();
	i.append("media_content_id", t), i.append("file", n);
	let a = await e.fetchWithAuth(xn, {
		method: "POST",
		body: i,
		signal: r
	});
	if (!a.ok) throw new An(a.status);
	let { media_content_id: o } = await a.json();
	return o;
}
// src/api/batch.ts
var Mn = 32, Nn = (e, t) => ({
	file: e,
	stem: gn(e.name, t)
});
function Pn(e, t) {
	let n = /* @__PURE__ */ new Map();
	for (let t of e) {
		let e = pn(t.stem);
		n.set(e, (n.get(e) ?? 0) + 1);
	}
	return e.map((e) => kn(e.file) ?? hn(e.stem, t) ?? ((n.get(pn(e.stem)) ?? 0) > 1 ? "duplicate" : void 0));
}
var Fn = (e, t) => t.some((t) => t.name === pn(e.stem));
function In(e, t) {
	let n = new Set(t.map((e) => e.name)), r = new Set(e.map((e) => pn(e.stem)).filter((e) => !n.has(e)));
	return n.size + r.size;
}
function Ln(e) {
	let t = e?.bitrate, n = t?.override ? t.value : t?.default, r = Number.parseInt(n ?? "", 10);
	return Number.isFinite(r) && r > 0 ? r : Mn;
}
function Rn(e, t) {
	return typeof e.duration == "number" && Number.isFinite(e.duration) ? Math.ceil(e.duration * t / 8) : e.file.type === "audio/mpeg" ? Math.ceil(e.file.size / 1e3) : null;
}
function zn(e, t, n) {
	let r = 0, i = 0;
	for (let n of e) {
		let e = Rn(n, t);
		e === null ? i += 1 : r += e;
	}
	return {
		neededKb: r,
		unknown: i,
		fits: n === null || !Number.isFinite(n) ? null : r < n
	};
}
function Bn(e, t = 5e3) {
	return new Promise((n) => {
		let r;
		try {
			r = URL.createObjectURL(e);
		} catch {
			n(null);
			return;
		}
		let i = new Audio(), a = (e) => {
			clearTimeout(o), i.removeAttribute("src"), URL.revokeObjectURL(r), n(e);
		}, o = setTimeout(() => a(null), t);
		i.preload = "metadata", i.addEventListener("loadedmetadata", () => a(Number.isFinite(i.duration) ? i.duration : null)), i.addEventListener("error", () => a(null)), i.src = r;
	});
}
// src/api/tts.ts
async function Vn(e) {
	let { providers: t } = await e.callWS({ type: "tts/engine/list" });
	return t.filter((e) => !e.deprecated).map((t) => {
		let n = e.states[t.engine_id]?.attributes.friendly_name;
		return {
			engine_id: t.engine_id,
			name: typeof n == "string" && n ? n : t.name ?? t.engine_id,
			languages: t.supported_languages ?? null
		};
	}).sort((e, t) => e.name.localeCompare(t.name));
}
async function Hn(e, t, n) {
	let { voices: r } = await e.callWS({
		type: "tts/engine/voices",
		engine_id: t,
		language: n
	});
	return r ?? [];
}
var Un = (e) => e.replace(/_/g, "-").toLowerCase();
function Wn(e, t, n) {
	if (e?.length) {
		for (let r of t) {
			if (!r) continue;
			let t = e.find((e) => Un(e) === Un(r));
			if (t) return t;
			let i = Un(r).split("-")[0], a = n && e.find((e) => Un(e) === `${i}-${n.toLowerCase()}`);
			if (a) return a;
			let o = e.find((e) => Un(e) === i || Un(e).startsWith(`${i}-`));
			if (o) return o;
		}
		return e[0];
	}
}
function Gn(e, t) {
	return t ? e === void 0 ? { options: {} } : typeof e != "object" || !e || Array.isArray(e) ? { problem: "object" } : { options: e } : { problem: "yaml" };
}
function Kn(e, t) {
	let n = e ? {
		...t,
		voice: e
	} : t;
	return Object.keys(n).length ? n : void 0;
}
var qn = class extends Error {};
async function Jn(e, t, n) {
	let r = await e.fetchWithAuth("/api/tts_get_url", {
		method: "POST",
		headers: { "Content-Type": "application/json" },
		body: JSON.stringify({
			engine_id: t.tts_entity,
			message: t.message,
			language: t.language,
			options: t.tts_options,
			cache: !1
		}),
		signal: n
	}), i = {};
	try {
		i = await r.json();
	} catch {}
	if (!r.ok || !i.path) throw new qn(i.message ?? (typeof i.error == "string" ? i.error : void 0) ?? `HTTP ${r.status}`);
	return i.path;
}
function Yn(e, t) {
	return [...e.replace(/ß/g, "ss").normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "_").replace(/^_+|_+$/g, "")].slice(0, Math.max(0, t - fn.length)).join("").replace(/_+$/, "");
}
var Xn = (e) => `skelly_ultra.tts.${e ?? "anyone"}`;
function Zn(e) {
	try {
		let t = JSON.parse(localStorage.getItem(Xn(e)) ?? "{}");
		if (typeof t != "object" || !t) return {};
		let { engine: n, language: r, voice: i } = t, a = (e) => typeof e == "string" ? e : void 0;
		return {
			engine: a(n),
			language: a(r),
			voice: a(i)
		};
	} catch {
		return {};
	}
}
function Qn(e, t) {
	try {
		localStorage.setItem(Xn(e), JSON.stringify(t));
	} catch {}
}
// src/components/jaw-fields.ts
var $n = "app", er = (e) => ({
	style: e.default_style,
	sensitivity: e.default_sensitivity
}), tr = (e, t) => e.style === t.style && e.sensitivity === t.sensitivity, nr = (e) => E.jawStyleNames[e] ?? e;
function rr(e) {
	return e ? e.style === $n ? E.jawLastApp : E.jawLast(nr(e.style), e.sensitivity) : E.jawNone;
}
var ir = (e) => [e.default_style, ...e.styles.filter((t) => t !== e.default_style)];
function ar(e, t, n, r, i = "jaw") {
	let a = t.style !== $n;
	return b`
		<div class="jaw-field">
			<label for="${i}-style">${E.jawStyle}</label>
			<select
				id="${i}-style"
				class="jaw-style"
				.value=${k(t.style)}
				?disabled=${n}
				@change=${(e) => r({
		...t,
		style: e.target.value
	})}
			>
				${ir(e).map((e) => b`<option value=${e} ?selected=${e === t.style}>
						${nr(e)}
					</option>`)}
			</select>
		</div>
		<div class="jaw-field">
			<label for="${i}-sensitivity">${E.jawSensitivity}</label>
			<span class="jaw-range">
				<span class="jaw-end">${E.jawFewer}</span>
				<input
					id="${i}-sensitivity"
					class="jaw-sensitivity"
					type="range"
					min=${e.min_sensitivity}
					max=${e.max_sensitivity}
					step="1"
					title=${E.jawSensitivityTitle(t.sensitivity)}
					.value=${k(String(t.sensitivity))}
					?disabled=${n || !a}
					@input=${(e) => r({
		...t,
		sensitivity: Number(e.target.value)
	})}
				/>
				<span class="jaw-end">${E.jawMore}</span>
				<output class="jaw-value" for="${i}-sensitivity">
					${t.sensitivity}
				</output>
			</span>
		</div>
		<p class="jaw-hint">
			${a ? E.jawSyllablesHint : E.jawAppHint}
		</p>
	`;
}
var or = o`
	.jaw-field {
		display: grid;
		grid-template-columns: 110px 1fr;
		align-items: center;
		gap: 8px;
		margin-top: 8px;
	}

	@media (max-width: 600px) {
		.jaw-field {
			grid-template-columns: 1fr;
			gap: 4px;
		}
	}

	.jaw-field select {
		justify-self: start;
		font: inherit;
		padding: 4px 8px;
		color: var(--primary-text-color);
		background: var(--card-background-color, #fff);
		border: 1px solid var(--divider-color);
		border-radius: 4px;
	}

	.jaw-range {
		display: flex;
		align-items: center;
		gap: 8px;
	}

	.jaw-range input[type="range"] {
		flex: 1;
		min-width: 120px;
		accent-color: var(--primary-color);
	}

	.jaw-end {
		font-size: 12px;
		color: var(--secondary-text-color);
	}

	.jaw-value {
		min-width: 1.5em;
		text-align: right;
		font-variant-numeric: tabular-nums;
	}

	.jaw-hint {
		margin: 8px 0 0;
		font-size: 12px;
		color: var(--secondary-text-color);
	}
`, sr = (e) => e < 1048576 ? `${Math.max(1, Math.round(e / 1024))} KB` : `${(e / 1048576).toFixed(1)} MB`;
function cr(e) {
	if (e instanceof An) {
		if (e.status === 401 || e.status === 403) return E.uploadFailed(E.uploadNotAllowed);
		if (e.status === 400) return E.uploadFailed(E.uploadRefused);
		if (e.status === 413) return E.uploadFailed(E.uploadTooLarge);
	}
	return E.uploadFailed(T(e));
}
var lr = (e) => e === "type" ? E.uploadType : e === "name" ? E.uploadName : E.uploadSize(sr(bn)), A = class extends S {
	constructor(...e) {
		super(...e), this.files = [], this.freeKb = null, this.readDuration = Bn, this._tab = "media", this._stem = "", this._suggested = "", this._batch = [], this._url = "", this._tts = { message: "" }, this._uploading = !1, this._dragOver = !1;
	}
	static {
		this.styles = [
			D,
			or,
			o`
			/* The settings boxes side by side when there's room */
			.settings {
				display: grid;
				grid-template-columns: minmax(0, 1fr);
				column-gap: 16px;
				align-items: start;
			}

			@media (min-width: 900px) {
				.settings.two {
					grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
				}
			}

			fieldset.jaw {
				margin: 16px 0 0;
				padding: 8px 12px 12px;
				border: 1px solid var(--divider-color);
				border-radius: 8px;
			}

			fieldset.jaw legend {
				padding: 0 4px;
				font-weight: 500;
			}

			dialog {
				box-sizing: border-box;
				width: ${It};
				max-height: calc(100vh - 32px);
				padding: 0;
				border: none;
				border-radius: var(--ha-dialog-border-radius, 12px);
				color: var(--primary-text-color);
				background: var(--card-background-color, #fff);
				box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
			}

			dialog[open] {
				display: flex;
				flex-direction: column;
			}

			dialog::backdrop {
				background: rgba(0, 0, 0, 0.4);
			}

			/* Full screen on phones, like HA's own dialogs */
			@media (max-width: 450px), (max-height: 500px) {
				dialog {
					width: 100vw;
					max-width: 100vw;
					height: 100%;
					max-height: 100%;
					margin: 0;
					border-radius: 0;
				}
			}

			header {
				padding: 20px 24px 0;
			}

			h2 {
				margin: 0;
				font-size: 20px;
				font-weight: 500;
			}

			[role="tablist"] {
				display: flex;
				gap: 4px;
				margin-top: 12px;
				border-bottom: 1px solid var(--divider-color);
			}

			[role="tab"] {
				font: inherit;
				font-size: 14px;
				font-weight: 500;
				color: var(--secondary-text-color);
				background: transparent;
				border: none;
				border-bottom: 2px solid transparent;
				padding: 8px 12px;
				cursor: pointer;
			}

			[role="tab"][aria-selected="true"] {
				color: var(--primary-color);
				border-bottom-color: var(--primary-color);
			}

			.body {
				flex: 1;
				overflow: auto;
				padding: 16px 24px 8px;
			}

			label.field {
				display: block;
				margin: 16px 0 4px;
				font-size: 14px;
				font-weight: 500;
				color: var(--secondary-text-color);
			}

			.name {
				display: flex;
				align-items: center;
				gap: 4px;
			}

			input[type="text"],
			input[type="url"] {
				box-sizing: border-box;
				flex: 1;
				width: 100%;
				min-width: 0;
				font: inherit;
				font-size: 16px;
				color: var(--primary-text-color);
				background: var(--card-background-color, #fff);
				border: 1px solid var(--divider-color);
				border-radius: 4px;
				padding: 8px;
			}

			input[aria-invalid="true"] {
				border-color: var(--error-color, #db4437);
			}

			.hint {
				display: flex;
				gap: 8px;
				margin-top: 4px;
				font-size: 12px;
				color: var(--secondary-text-color);
			}

			.hint .text {
				flex: 1;
			}

			.hint .counter {
				font-variant-numeric: tabular-nums;
			}

			.problem,
			.error {
				color: var(--error-color, #db4437);
			}

			.warning {
				color: var(--warning-color, #ffa600);
			}

			.notice {
				margin: 8px 0;
				font-size: 14px;
			}

			.drop {
				display: flex;
				flex-direction: column;
				align-items: center;
				justify-content: center;
				gap: 8px;
				min-height: 120px;
				padding: 16px;
				text-align: center;
				border: 2px dashed var(--divider-color);
				border-radius: 8px;
				cursor: pointer;
			}

			.drop.over {
				border-color: var(--primary-color);
				background: rgba(var(--rgb-primary-color, 3, 169, 244), 0.08);
			}

			.drop input {
				position: absolute;
				width: 1px;
				height: 1px;
				opacity: 0;
			}

			.drop:focus-within {
				outline: 2px solid var(--primary-color);
				outline-offset: 2px;
			}

			ol.batch {
				margin: 12px 0 0;
				padding: 0;
				list-style: none;
			}

			ol.batch li {
				padding: 8px 0;
				border-bottom: 1px solid var(--divider-color);
			}

			button.remove {
				display: inline-flex;
				color: var(--secondary-text-color);
				background: transparent;
				border: none;
				border-radius: 50%;
				padding: 4px;
				cursor: pointer;
				--mdc-icon-size: 20px;
			}

			button.remove:hover {
				background: var(--secondary-background-color);
			}

			.chosen {

				font-weight: 500;
				word-break: break-word;
			}

			footer {
				display: flex;
				align-items: center;
				justify-content: flex-end;
				gap: 8px;
				padding: 12px 24px 16px;
				border-top: 1px solid var(--divider-color);
			}

			footer .reason {
				flex: 1;
				font-size: 12px;
				color: var(--secondary-text-color);
			}

			footer button {
				font: inherit;
				font-size: 14px;
				font-weight: 500;
				color: var(--primary-color);
				background: transparent;
				border: none;
				border-radius: 4px;
				padding: 8px 12px;
				cursor: pointer;
			}

			footer button:hover:not(:disabled) {
				background: var(--secondary-background-color);
			}

			footer button.send {
				color: var(--text-primary-color, #fff);
				background: var(--primary-color);
			}

			footer button:disabled {
				color: var(--disabled-text-color, #999);
				background: transparent;
				cursor: default;
			}
		`
		];
	}
	get _canUpload() {
		return this.hass?.user?.is_admin === !0;
	}
	get _tabs() {
		return this._canUpload ? [
			"upload",
			"tts",
			"media",
			"url"
		] : [
			"tts",
			"media",
			"url"
		];
	}
	async open() {
		this._abort?.abort(), this._tab = this._canUpload && this.uploadTarget ? "upload" : "media", this._stem = "", this._suggested = "", this._file = void 0, this._batch = [], this._url = "", this._media = void 0, this._tts = { message: "" }, this._ttsForm?.reset(), this._uploading = !1, this._error = void 0, this._dragOver = !1, this._jaw = void 0, await this.updateComplete, this._dialog && !this._dialog.open && this._dialog.showModal();
	}
	get isOpen() {
		return this._dialog?.open ?? !1;
	}
	get _ttsForm() {
		return this.renderRoot.querySelector("sk-tts-form");
	}
	close() {
		this._abort?.abort(), this._ttsForm?.stopPreview(), this._abort = void 0, this._dialog?.open && this._dialog.close();
	}
	render() {
		return b`
			<dialog aria-labelledby="title" @close=${this._onClose}>
				${this._renderContent()}
			</dialog>
		`;
	}
	_renderContent() {
		let e = this.profile;
		if (!e) return x;
		let t = this._tabs, n = t.includes(this._tab) ? this._tab : t[0], r = this._blockedReason(e, n);
		return b`
			<header>
				<h2 id="title">${E.addDialogTitle}</h2>
				<div role="tablist">
					${t.map((e) => b`<button
							role="tab"
							id="tab-${e}"
							aria-selected=${e === n ? "true" : "false"}
							aria-controls="panel"
							?disabled=${this._uploading}
							@click=${() => this._selectTab(e)}
						>
							${this._tabLabel(e)}
						</button>`)}
				</div>
			</header>
			<div class="body" id="panel" role="tabpanel" aria-labelledby="tab-${n}">
				<sk-tts-form
					.hass=${this.hass}
					?hidden=${n !== "tts"}
					?active=${n === "tts"}
					?disabled=${this.readOnlyReason !== void 0}
					@sk-tts-change=${this._onTtsChange}
				></sk-tts-form>
				${this._renderSource(n)}
				${n === "upload" && this._batch.length ? this._renderBatch(e) : this._renderName(e)}
				<div class="settings ${this._sendJaw ? "two" : ""}">
					${this._renderJaw()}
					<sk-transfer-settings
						.hass=${this.hass}
						.settings=${this.transferSettings}
						?disabled=${this._uploading}
					></sk-transfer-settings>
				</div>
				${this._error ? b`<p class="notice error" role="alert">${this._error}</p>` : x}
			</div>
			<footer>
				<span class="reason">${this._uploading ? E.uploading : this.readOnlyReason ?? ""}</span>
				<button class="cancel" @click=${this.close}>${E.cancel}</button>
				<button
					class="send"
					title=${r ?? E.send}
					?disabled=${r !== void 0}
					@click=${() => this._send(n)}
				>
					${this._uploading ? E.uploading : n === "upload" && this._batch.length ? E.sendMany(this._batch.length) : E.send}
				</button>
			</footer>
		`;
	}
	_tabLabel(e) {
		return e === "upload" ? E.tabUpload : e === "tts" ? E.tabTts : e === "media" ? E.tabMedia : E.tabUrl;
	}
	_renderSource(e) {
		if (e === "upload") return this._renderUpload();
		if (e === "tts") return x;
		if (e === "media") return b`<sk-media-browser
				.hass=${this.hass}
				.selected=${this._media?.media_content_id}
				@sk-media-pick=${this._onMediaPick}
			></sk-media-browser>`;
		let t = this._url.trim() !== "" && !yn(this._url);
		return b`
			<label class="field" for="url">${E.urlLabel}</label>
			<input
				id="url"
				type="url"
				inputmode="url"
				autocomplete="off"
				placeholder="https://"
				aria-invalid=${t ? "true" : "false"}
				aria-describedby="url-hint"
				.value=${k(this._url)}
				@input=${this._onUrlInput}
			/>
			<div class="hint" id="url-hint">
				<span class="text problem">${t ? E.urlInvalid : ""}</span>
			</div>
		`;
	}
	_renderUpload() {
		if (!this.uploadTarget) return b`<p class="notice warning">${E.uploadNoFolder}</p>`;
		let e = this._file, t = e ? kn(e) : void 0;
		return b`
			<label
				class="drop ${this._dragOver ? "over" : ""}"
				@dragover=${this._onDragOver}
				@dragleave=${this._onDragLeave}
				@drop=${this._onDrop}
			>
				<ha-icon icon="mdi:upload"></ha-icon>
				<span>${E.uploadChoose}</span>
				${e ? b`<span class="chosen">
								${E.uploadChosen(e.name, sr(e.size))}
							</span>` : this._batch.length ? b`<span class="chosen">
									${E.batchChosen(this._batch.length)}
								</span>` : x}
				<input
					type="file"
					accept="audio/*"
					multiple
					?disabled=${this._uploading}
					@change=${this._onFileInput}
				/>
			</label>
			${t ? b`<p class="notice problem" role="alert">
							${lr(t)}
						</p>` : b`<p class="notice secondary">${E.uploadSaved}</p>`}
		`;
	}
	_renderName(e) {
		let t = e.max_filename_length, n = pn(this._stem), r = this._stem === "" ? void 0 : hn(this._stem, t), i = r === void 0 && this._stem !== "" && this.files.some((e) => e.name === n), a = r === "slash" ? E.filenameSlash : r === "long" ? E.filenameLong(t) : r === "empty" ? E.filenameEmpty : i ? E.filenameReplaces : "";
		return b`
			<label class="field" for="name">${E.filenameLabel}</label>
			<div class="name">
				<input
					id="name"
					type="text"
					autocomplete="off"
					spellcheck="false"
					aria-invalid=${r ? "true" : "false"}
					aria-describedby="name-hint"
					.value=${k(this._stem)}
					?disabled=${this._uploading}
					@input=${this._onNameInput}
				/>
				<span aria-hidden="true">${fn}</span>
			</div>
			<div class="hint" id="name-hint">
				<span class="text ${r ? "problem" : i ? "warning" : ""}"
					>${a}</span
				>
				<span class="counter">${mn(n)} / ${t}</span>
			</div>
		`;
	}
	_renderBatch(e) {
		let t = e.max_filename_length, n = Pn(this._batch, t), r = In(this._batch, this.files), i = this._batchSpace(), a = dt(this.freeKb);
		return b`
			<ol class="batch">
				${this._batch.map((e, r) => {
			let i = n[r], a = !i && Fn(e, this.files), o = pn(e.stem);
			return b`<li>
						<div class="name">
							<input
								type="text"
								class="stem"
								autocomplete="off"
								spellcheck="false"
								aria-label=${E.filenameLabel}
								aria-invalid=${i ? "true" : "false"}
								.value=${k(e.stem)}
								?disabled=${this._uploading}
								@input=${(e) => this._onBatchName(r, e)}
							/>
							<span aria-hidden="true">${fn}</span>
							<button
								class="remove"
								title=${E.batchRemove(e.file.name)}
								aria-label=${E.batchRemove(e.file.name)}
								@click=${() => this._removeFromBatch(r)}
							>
								<ha-icon icon="mdi:close"></ha-icon>
							</button>
						</div>
						<div class="hint">
							<span class="text ${i ? "problem" : a ? "warning" : ""}">
								${i ? this._entryMessage(i, t) : a ? E.filenameReplaces : E.uploadChosen(e.file.name, sr(e.file.size))}
							</span>
							<span class="counter">${mn(o)} / ${t}</span>
						</div>
					</li>`;
		})}
			</ol>
			${r > 30 ? b`<p class="notice problem" role="alert">
							${E.batchTooMany(r, 30)}
						</p>` : x}
			${a === null ? x : b`<p
							class="notice ${i.fits === !1 ? "problem" : "secondary"}"
							role=${i.fits === !1 ? "alert" : x}
						>
							${i.fits === !1 ? E.batchNoSpace(dt(i.neededKb) ?? "", a) : E.batchSpace(dt(i.neededKb) ?? "", a)}
							${i.unknown ? E.batchSpaceUnknown(i.unknown) : ""}
						</p>`}
			<p class="notice secondary">${E.uploadSaved}</p>
		`;
	}
	_entryMessage(e, t) {
		switch (e) {
			case "type":
			case "size":
			case "name": return lr(e);
			case "slash": return E.filenameSlash;
			case "long": return E.filenameLong(t);
			case "empty": return E.filenameEmpty;
			case "duplicate": return E.batchDuplicate;
		}
	}
	_batchSpace() {
		return zn(this._batch.map((e) => e.duration === void 0 ? {
			...e,
			duration: null
		} : e), Ln(this.transferSettings), this.freeKb);
	}
	_batchBlockedReason(e) {
		if (Pn(this._batch, e.max_filename_length).some((e) => e !== void 0)) return E.batchFix;
		let t = In(this._batch, this.files);
		if (t > 30) return E.batchTooMany(t, 30);
		if (this._batch.some((e) => e.duration === void 0)) return E.batchReading;
		let n = this._batchSpace(), r = dt(this.freeKb);
		if (n.fits === !1 && r !== null) return E.batchNoSpace(dt(n.neededKb) ?? "", r);
	}
	_onBatchName(e, t) {
		let n = t.target.value;
		this._batch = this._batch.map((t, r) => r === e ? {
			...t,
			stem: n
		} : t);
	}
	_removeFromBatch(e) {
		this._batch = this._batch.filter((t, n) => n !== e);
	}
	_blockedReason(e, t) {
		if (this._uploading) return E.uploading;
		if (this.readOnlyReason) return this.readOnlyReason;
		if (t === "upload") {
			if (!this.uploadTarget) return E.uploadNoFolder;
			if (this._batch.length) return this._batchBlockedReason(e);
			if (!this._file) return E.uploadChoose;
			let t = kn(this._file);
			if (t) return lr(t);
		} else if (t === "tts") {
			if (!this._tts.speech) return this._tts.problem ?? E.ttsNoMessage;
		} else if (t === "media") {
			if (!this._media) return E.mediaPick;
		} else if (!yn(this._url)) return E.urlInvalid;
		let n = hn(this._stem, e.max_filename_length);
		if (n) return n === "slash" ? E.filenameSlash : n === "long" ? E.filenameLong(e.max_filename_length) : E.filenameEmpty;
	}
	_selectTab(e) {
		e !== "tts" && this._ttsForm?.pausePreview(), this._tab = e, this._error = void 0;
		let t = e === "upload" ? this._file?.name : e === "media" ? this._media?.title : e === "url" ? _n(this._url) : void 0;
		e === "tts" ? this._suggestStem(this._ttsStem()) : this._suggest(t ?? "");
	}
	_ttsStem() {
		let e = this.profile?.max_filename_length ?? 0;
		return this._tts.message.trim() ? Yn(this._tts.message, e) || "tts" : "";
	}
	_suggest(e) {
		let t = this.profile?.max_filename_length ?? 0;
		this._suggestStem(gn(e, t));
	}
	_suggestStem(e) {
		this._stem === this._suggested && (this._stem = e), this._suggested = e;
	}
	_onNameInput(e) {
		this._stem = e.target.value;
	}
	_onUrlInput(e) {
		this._url = e.target.value, this._error = void 0, this._suggest(yn(this._url) ? _n(this._url) : "");
	}
	_onTtsChange(e) {
		this._tts = e.detail, this._error = void 0, this._tab === "tts" && this._suggestStem(this._ttsStem());
	}
	_onMediaPick(e) {
		this._media = e.detail.item, this._error = void 0, this._suggest(e.detail.item.title);
	}
	_onFileInput(e) {
		let t = e.target;
		this._pickFiles([...t.files ?? []]), t.value = "";
	}
	_pickFiles(e) {
		if (e.length === 1) this._batch = [], this._pickFile(e[0]);
		else if (e.length > 1) {
			let t = this.profile?.max_filename_length ?? 0;
			this._file = void 0, this._error = void 0, this._batch = e.map((e) => Nn(e, t)), this._suggest(""), this._readDurations(this._batch);
		}
	}
	_readDurations(e) {
		for (let t of e) this.readDuration(t.file).catch(() => null).then((e) => {
			this._batch = this._batch.map((n) => n.file === t.file ? {
				...n,
				duration: e
			} : n);
		});
	}
	_pickFile(e) {
		this._file = e, this._error = void 0, this._suggest(e.name);
	}
	_onDragOver(e) {
		!this._uploading && e.dataTransfer?.types.includes("Files") && (e.preventDefault(), this._dragOver = !0);
	}
	_onDragLeave() {
		this._dragOver = !1;
	}
	_onDrop(e) {
		e.preventDefault(), this._dragOver = !1, this._uploading || this._pickFiles([...e.dataTransfer?.files ?? []]);
	}
	_renderJaw() {
		let e = this.jaw, t = this._sendJaw;
		return !e || !t ? x : b`
			<fieldset class="jaw">
				<legend>${E.jawTitle}</legend>
				${ar(e, t, this._uploading, (e) => {
			this._jaw = e;
		})}
			</fieldset>
		`;
	}
	get _sendJaw() {
		if (this.jaw?.supported) return this._jaw ?? er(this.jaw);
	}
	async _send(e) {
		let t = this.profile;
		if (!t || this._blockedReason(t, e) !== void 0) return;
		let n = pn(this._stem), r = this._sendJaw;
		if (e === "tts") {
			let e = this._tts.speech;
			e && (this.send?.({
				speech: e,
				filename: n,
				jaw: r
			}), this.close());
			return;
		}
		let i;
		if (e === "upload" && this._batch.length) this.sendBatch?.(this._batch.map((e) => ({
			file: e.file,
			filename: pn(e.stem)
		})), r), this.close();
		else {
			if (e === "upload") {
				let e = this.hass, t = this.uploadTarget, n = this._file;
				if (!e || !t || !n) return;
				let r = new AbortController();
				this._abort = r, this._uploading = !0, this._error = void 0;
				try {
					i = await jn(e, t, n, r.signal);
				} catch (e) {
					r.signal.aborted || (this._error = cr(e));
					return;
				} finally {
					this._abort === r && (this._abort = void 0, this._uploading = !1);
				}
				if (r.signal.aborted || !this.isOpen) return;
			} else if (e === "media") {
				if (!this._media) return;
				i = this._media.media_content_id;
			} else {
				let e = vn(this._url);
				if (!e) return;
				i = e;
			}
			this.send?.({
				filePath: i,
				filename: n,
				jaw: r
			}), this.close();
		}
	}
	_onClose() {
		this._abort?.abort(), this._ttsForm?.stopPreview(), this._abort = void 0, this._uploading = !1, this.requestUpdate();
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this.close();
	}
};
O([C({ attribute: !1 })], A.prototype, "hass", void 0), O([C({ attribute: !1 })], A.prototype, "profile", void 0), O([C({ attribute: !1 })], A.prototype, "files", void 0), O([C({ attribute: !1 })], A.prototype, "uploadTarget", void 0), O([C({ attribute: !1 })], A.prototype, "readOnlyReason", void 0), O([C({ attribute: !1 })], A.prototype, "send", void 0), O([C({ attribute: !1 })], A.prototype, "sendBatch", void 0), O([C({ attribute: !1 })], A.prototype, "freeKb", void 0), O([C({ attribute: !1 })], A.prototype, "readDuration", void 0), O([C({ attribute: !1 })], A.prototype, "transferSettings", void 0), O([C({ attribute: !1 })], A.prototype, "jaw", void 0), O([w()], A.prototype, "_tab", void 0), O([w()], A.prototype, "_stem", void 0), O([w()], A.prototype, "_suggested", void 0), O([w()], A.prototype, "_file", void 0), O([w()], A.prototype, "_batch", void 0), O([w()], A.prototype, "_url", void 0), O([w()], A.prototype, "_media", void 0), O([w()], A.prototype, "_tts", void 0), O([w()], A.prototype, "_uploading", void 0), O([w()], A.prototype, "_error", void 0), O([w()], A.prototype, "_dragOver", void 0), O([w()], A.prototype, "_jaw", void 0), O([qe("dialog")], A.prototype, "_dialog", void 0);
// src/components/sk-confirm.ts
var ur = class extends S {
	static {
		this.styles = [D, o`
			dialog {
				max-width: min(400px, calc(100vw - 32px));
				padding: 24px;
				border: none;
				border-radius: var(--ha-dialog-border-radius, 12px);
				color: var(--primary-text-color);
				background: var(--card-background-color, #fff);
				box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
			}

			dialog::backdrop {
				background: rgba(0, 0, 0, 0.4);
			}

			h2 {
				margin: 0 0 12px;
				font-size: 20px;
				font-weight: 500;
			}

			p {
				margin: 0 0 24px;
				word-break: break-word;
			}

			.buttons {
				display: flex;
				justify-content: flex-end;
				gap: 8px;
			}

			button {
				font: inherit;
				font-size: 14px;
				font-weight: 500;
				color: var(--primary-color);
				background: transparent;
				border: none;
				border-radius: 4px;
				padding: 8px 12px;
				cursor: pointer;
			}

			button:hover {
				background: var(--secondary-background-color);
			}

			button.destructive {
				color: var(--error-color, #db4437);
			}
		`];
	}
	async ask(e) {
		this._resolve?.(!1), this._options = e, await this.updateComplete;
		let t = new Promise((e) => {
			this._resolve = e;
		});
		return this._dialog && !this._dialog.open && this._dialog.showModal(), t;
	}
	render() {
		let e = this._options;
		return b`
			<dialog
				aria-labelledby="title"
				@cancel=${this._onCancel}
				@close=${this._onClose}
			>
				<h2 id="title">${e?.title}</h2>
				<p>${e?.message}</p>
				<div class="buttons">
					<button class="cancel" @click=${() => this._answer(!1)}>
						${E.cancel}
					</button>
					<button
						class="confirm ${e?.destructive ? "destructive" : ""}"
						@click=${() => this._answer(!0)}
					>
						${e?.confirmLabel}
					</button>
				</div>
			</dialog>
		`;
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._answer(!1);
	}
	_onCancel() {
		this._answer(!1);
	}
	_onClose() {
		this._dialog?.open || this._answer(!1);
	}
	_answer(e) {
		let t = this._resolve;
		this._resolve = void 0, this._dialog?.open && this._dialog.close(), t?.(e);
	}
};
O([w()], ur.prototype, "_options", void 0), O([qe("dialog")], ur.prototype, "_dialog", void 0);
var dr = [
	"custom",
	"halloween",
	"christmas"
], fr = {
	1: ["#fd942a", "#7637fd"],
	2: ["#960100", "#036400"]
};
function pr(e) {
	return {
		movements: [...e.movements],
		eye_icon: e.eye_icon,
		lights: e.lights.map((e) => ({
			...e,
			rgb: [...e.rgb]
		})),
		light_scene: e.light_scene ?? null
	};
}
function mr(e, t, n) {
	if (t.includes(n)) return t.filter((e) => e !== n);
	if (n === "all") return ["all"];
	let r = [...t.filter((e) => e !== "all"), n], i = e.movements.map((e) => e.part);
	return r.sort((e, t) => i.indexOf(e) - i.indexOf(t));
}
var hr = (e, t) => e.length === t.length && e.every((e) => t.includes(e)), gr = (e, t) => e.length === t.length && e.every((e, n) => e === t[n]);
function _r(e, t) {
	let n = {};
	hr(e.movements, t.movements) || (n.movements = [...t.movements]), t.eye_icon !== null && t.eye_icon !== e.eye_icon && (n.eye_icon = t.eye_icon), t.light_scene !== null && t.light_scene !== e.light_scene && (n.light_scene = t.light_scene);
	let r = [];
	for (let n of t.lights) {
		let t = e.lights.find((e) => e.channel === n.channel), i = { channel: n.channel };
		t && t.brightness === n.brightness || (i.brightness = n.brightness), t && t.effect_mode === n.effect_mode || (i.effect_mode = n.effect_mode), t && t.effect_speed === n.effect_speed || (i.effect_speed = n.effect_speed), t && gr(t.rgb, n.rgb) || (i.rgb = [...n.rgb]), t && t.color_cycle === n.color_cycle || (i.color_cycle = n.color_cycle), Object.keys(i).length > 1 && r.push(i);
	}
	return r.length && (n.lights = r), n;
}
var vr = (e) => Object.keys(e).length > 0;
function yr(e, t) {
	return !vr(_r(e, t)) && !vr(_r(t, e));
}
function br(e, t) {
	return e.light_modes[t - 1]?.toLowerCase() !== "static";
}
function xr(e) {
	return `#${e.map((e) => Math.max(0, Math.min(255, Math.round(e))).toString(16).padStart(2, "0")).join("")}`;
}
function Sr(e) {
	let t = /^#?([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})$/i.exec(e.trim());
	return t ? [
		Number.parseInt(t[1], 16),
		Number.parseInt(t[2], 16),
		Number.parseInt(t[3], 16)
	] : null;
}
function Cr(e, t, n, r) {
	return Number.isFinite(e) ? Math.max(t, Math.min(n, Math.round(e))) : r;
}
// src/components/sk-edit-dialog.ts
var j = class extends S {
	constructor(...e) {
		super(...e), this.playing = !1, this._saving = !1, this._applying = !1;
	}
	static {
		this.styles = [
			D,
			or,
			o`
			dialog {
				box-sizing: border-box;
				width: ${It};
				max-height: calc(100vh - 32px);
				padding: 0;
				border: none;
				border-radius: var(--ha-dialog-border-radius, 12px);
				color: var(--primary-text-color);
				background: var(--card-background-color, #fff);
				box-shadow: 0 4px 16px rgba(0, 0, 0, 0.4);
			}

			dialog[open] {
				display: flex;
				flex-direction: column;
			}

			dialog::backdrop {
				background: rgba(0, 0, 0, 0.4);
			}

			/* Full screen on phones, like HA's own dialogs */
			@media (max-width: 450px), (max-height: 500px) {
				dialog {
					width: 100vw;
					max-width: 100vw;
					height: 100%;
					max-height: 100%;
					margin: 0;
					border-radius: 0;
				}
			}

			header {
				padding: 20px 24px 8px;
			}

			h2 {
				margin: 0;
				font-size: 20px;
				font-weight: 500;
				word-break: break-word;
			}

			.body {
				flex: 1;
				overflow: auto;
				padding: 0 24px 8px;
			}

			/* Two columns when there's room: what moves and shows on the
			   left, the lights and mouth movement on the right */
			.columns {
				display: grid;
				grid-template-columns: minmax(0, 1fr);
				column-gap: 32px;
			}

			@media (min-width: 900px) {
				.columns {
					grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
				}
			}

			/* Lines the lights up with the first heading on the left; on one
			   column, spaces them from the light scenes */
			.column + .column {
				padding-top: 16px;
			}

			h3 {
				margin: 16px 0 8px;
				font-size: 14px;
				font-weight: 500;
				color: var(--secondary-text-color);
			}

			.notice {
				margin: 8px 0;
				padding: 8px 12px;
				border-radius: 4px;
				background: var(--secondary-background-color);
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 8px;
			}

			.notice.warning {
				border-left: 4px solid var(--warning-color, #ffa600);
			}

			.notice.error {
				border-left: 4px solid var(--error-color, #db4437);
				color: var(--error-color, #db4437);
			}

			.choices {
				display: flex;
				flex-wrap: wrap;
				gap: 8px;
			}

			.choice {
				display: inline-flex;
				flex-direction: column;
				align-items: center;
				gap: 4px;
				min-width: 64px;
				padding: 6px;
				font: inherit;
				font-size: 12px;
				color: var(--primary-text-color);
				background: transparent;
				border: 2px solid var(--divider-color);
				border-radius: 8px;
				cursor: pointer;
			}

			.choice[aria-pressed="true"] {
				border-color: var(--primary-color);
				background: rgba(var(--rgb-primary-color, 3, 169, 244), 0.12);
			}

			.choice:disabled {
				cursor: default;
				opacity: 0.5;
			}

			.glyph {
				display: inline-block;
				width: 36px;
				height: 36px;
				background-color: var(--primary-text-color);
				-webkit-mask: var(--sk-icon) center / contain no-repeat;
				mask: var(--sk-icon) center / contain no-repeat;
			}

			.eyes .choice {
				min-width: 0;
				padding: 2px;
			}

			.eyes img {
				display: block;
				width: 40px;
				height: 40px;
				object-fit: contain;
			}

			.choices + fieldset {
				margin-top: 16px;
			}

			fieldset {
				margin: 0 0 12px;
				padding: 8px 12px 12px;
				border: 1px solid var(--divider-color);
				border-radius: 8px;
			}

			legend {
				padding: 0 4px;
				font-weight: 500;
			}

			.field {
				display: grid;
				grid-template-columns: 110px 1fr;
				align-items: center;
				gap: 8px;
				margin-top: 8px;
			}

			@media (max-width: 600px) {
				.field {
					grid-template-columns: 1fr;
					gap: 4px;
				}
			}

			.inline {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 8px;
			}

			input[type="range"] {
				flex: 1;
				min-width: 120px;
				accent-color: var(--primary-color);
			}

			input[type="number"] {
				width: 4.5em;
				font: inherit;
				padding: 4px;
				color: var(--primary-text-color);
				background: var(--card-background-color, #fff);
				border: 1px solid var(--divider-color);
				border-radius: 4px;
			}

			input[type="color"] {
				width: 44px;
				height: 32px;
				padding: 0;
				border: 1px solid var(--divider-color);
				border-radius: 4px;
				background: transparent;
			}

			select {
				font: inherit;
				padding: 4px 8px;
				color: var(--primary-text-color);
				background: var(--card-background-color, #fff);
				border: 1px solid var(--divider-color);
				border-radius: 4px;
			}

			label.check {
				display: inline-flex;
				align-items: center;
				gap: 6px;
			}

			.rgb label {
				display: inline-flex;
				align-items: center;
				gap: 2px;
				font-size: 12px;
				color: var(--secondary-text-color);
			}

			.jaw-apply {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 8px;
				margin-top: 8px;
			}

			.jaw-last {
				flex: 1;
				font-size: 12px;
				color: var(--secondary-text-color);
			}

			button.apply {
				font: inherit;
				font-size: 14px;
				font-weight: 500;
				color: var(--primary-color);
				background: transparent;
				border: 1px solid var(--primary-color);
				border-radius: 4px;
				padding: 6px 12px;
				cursor: pointer;
			}

			button.apply:disabled {
				color: var(--disabled-text-color, #999);
				border-color: var(--divider-color);
				cursor: default;
			}

			footer {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 8px;
				padding: 12px 24px 16px;
				border-top: 1px solid var(--divider-color);
			}

			.spacer {
				flex: 1;
			}

			footer button {
				display: inline-flex;
				align-items: center;
				gap: 4px;
				font: inherit;
				font-size: 14px;
				font-weight: 500;
				color: var(--primary-color);
				background: transparent;
				border: none;
				border-radius: 4px;
				padding: 8px 12px;
				cursor: pointer;
			}

			footer button:hover:not(:disabled) {
				background: var(--secondary-background-color);
			}

			footer button.save {
				color: var(--text-primary-color, #fff);
				background: var(--primary-color);
			}

			footer button:disabled {
				color: var(--disabled-text-color, #999);
				background: transparent;
				cursor: default;
			}
		`
		];
	}
	async open(e) {
		this._editing = e, this._base = pr(e), this._draft = pr(e), this._saving = !1, this._error = void 0, this._resetJaw(e), await this.updateComplete, this._dialog && !this._dialog.open && this._dialog.showModal();
	}
	_resetJaw(e) {
		let t = e.jaw ?? (this.jaw ? er(this.jaw) : void 0);
		this._jawBase = t, this._jaw = t, this._applying = !1, this._jawError = void 0;
	}
	get _jawPending() {
		return this._jawUsable && this._jaw !== void 0 && this._jawBase !== void 0 && !tr(this._jaw, this._jawBase);
	}
	get _jawUsable() {
		let e = this.file ?? this._editing;
		return !!(this.jaw?.supported && e?.saved_copy && this.applyJaw);
	}
	get isOpen() {
		return this._dialog?.open ?? !1;
	}
	close() {
		this._dialog?.open && this._dialog.close(), this._forget();
	}
	_forget() {
		this._editing && (this._editing = void 0, this._base = void 0, this._draft = void 0, this._jawBase = void 0, this._jaw = void 0, this.dispatchEvent(new CustomEvent("sk-edit-closed", {
			bubbles: !0,
			composed: !0
		})));
	}
	render() {
		let e = this.profile, t = this._draft, n = this._editing;
		return b`
			<dialog
				aria-labelledby="title"
				@cancel=${this._onCancel}
				@close=${this._onClose}
			>
				${e && t && n ? this._renderContent(e, t, n) : x}
			</dialog>
		`;
	}
	_renderContent(e, t, n) {
		let r = _r(this._base, t), i = this.file, a = i === null, o = !this._saving && i != null && !yr(pr(i), this._base), s = this.readOnlyReason ?? (a ? E.editGone : void 0);
		return b`
			<header>
				<h2 id="title">${E.editTitle(n.name)}</h2>
			</header>
			<div class="body">
				${a ? b`<div class="notice warning" role="status">${E.editGone}</div>` : x}
				${o ? b`<div class="notice warning" role="status">
								<span>${E.editChanged}</span>
								<button class="reload" @click=${this._reload}>
									${E.editReload}
								</button>
							</div>` : x}
				${this.readOnlyReason ? b`<div class="notice warning" role="status">${this.readOnlyReason}</div>` : x}
				<div class="columns">
				<div class="column">
				${this._renderMovements(e, t)}
				${e.eye_icons.length ? this._renderEyes(e, t) : x}
				${t.light_scene === null ? x : this._renderScenes(t)}
				</div>
				<div class="column">
				${e.lights.map((n) => {
			let r = t.lights.find((e) => e.channel === n.channel);
			return r ? this._renderLight(e, n.label, r, t.light_scene !== null && t.light_scene !== 0) : x;
		})}
				${this.jaw?.supported ? this._renderJaw(this.jaw, i ?? n, s) : x}
				</div>
				</div>
				${this._error ? b`<div class="notice error" role="alert">
								${E.editFailed(this._error)}
							</div>` : x}
			</div>
			<footer>
				<button
					class="preview"
					title=${this.playing ? E.stop : E.editPreviewTitle}
					?disabled=${a || this.readOnlyReason !== void 0}
					@click=${this._preview}
				>
					<ha-icon icon=${this.playing ? "mdi:stop" : "mdi:play"}></ha-icon>
					${this.playing ? E.stop : E.editPreview}
				</button>
				<span class="spacer"></span>
				<button
					class="cancel"
					?disabled=${this._saving}
					@click=${this._cancel}
				>
					${E.cancel}
				</button>
				<button
					class="save"
					title=${s ?? (vr(r) || this._jawPending ? E.save : E.editNothing)}
					?disabled=${this._saving || this._applying || s !== void 0 || !(vr(r) || this._jawPending)}
					@click=${this._save}
				>
					${this._saving ? E.saving : E.save}
				</button>
			</footer>
		`;
	}
	_renderJaw(e, t, n) {
		let r = this._jaw ?? t.jaw ?? er(e), i = !this._jawUsable || n !== void 0 || this._saving || this._applying, a = t.jaw !== null && tr(r, t.jaw);
		return b`
			<fieldset class="jaw">
			<legend id="jaw">${E.jawTitle}</legend>
			${t.saved_copy ? x : b`<div class="notice warning" role="status">${E.jawNoCopy}</div>`}
			${ar(e, r, i, (e) => {
			this._jaw = e, this._jawError = void 0;
		})}
			<div class="jaw-apply">
				<span class="jaw-last">${rr(t.jaw)}</span>
				<button
					class="apply"
					title=${n ?? E.jawApplyTitle}
					?disabled=${i || a}
					@click=${this._applyJaw}
				>
					${this._applying ? E.jawApplying : E.jawApply}
				</button>
			</div>
			${this._jawError ? b`<div class="notice error" role="alert">
							${E.jawFailed(this._jawError)}
						</div>` : x}
			</fieldset>
		`;
	}
	async _applyJaw() {
		let e = this._editing, t = this._jaw;
		if (e && t && this.applyJaw && !this._applying) {
			this._applying = !0, this._jawError = void 0;
			try {
				await this.applyJaw(this.file ?? e, t), this._editing === e && (this._jawBase = t);
			} catch (t) {
				this._editing === e && (this._jawError = T(t));
			} finally {
				this._applying = !1;
			}
		}
	}
	_renderMovements(e, t) {
		return b`
			<h3 id="movement">${E.columnMovement}</h3>
			<div class="choices" role="group" aria-labelledby="movement">
				${e.movements.map((e) => b`<button
						class="choice movement"
						data-part=${e.part}
						aria-pressed=${t.movements.includes(e.part) ? "true" : "false"}
						title=${e.part === "all" ? E.editAllTitle : e.label}
						@click=${() => this._toggleMovement(e.part)}
					>
						<span class="glyph" style="--sk-icon: url('${e.icon_url}')"></span>
						${e.label}
					</button>`)}
			</div>
			${t.movements.length ? x : b`<p class="secondary">${E.noMovement}</p>`}
		`;
	}
	_renderEyes(e, t) {
		return b`
			<h3 id="eye">${E.editEye}</h3>
			<div class="choices eyes" role="group" aria-labelledby="eye">
				${e.eye_icons.map((e) => b`<button
						class="choice eye"
						data-value=${e.value}
						aria-pressed=${t.eye_icon === e.value ? "true" : "false"}
						aria-label=${e.label}
						title=${e.label}
						@click=${() => this._update({ eye_icon: e.value })}
					>
						<img src=${e.url} alt="" loading="lazy" />
					</button>`)}
			</div>
		`;
	}
	_renderScenes(e) {
		return b`
			<h3 id="scene">${E.editScene}</h3>
			<div class="choices" role="group" aria-labelledby="scene">
				${dr.map((t, n) => b`<button
						class="choice scene"
						data-scene=${t}
						aria-pressed=${e.light_scene === n ? "true" : "false"}
						title=${E.editSceneTitles[n]}
						@click=${() => this._update({ light_scene: n })}
					>
						${E.editSceneNames[n]}
					</button>`)}
			</div>
		`;
	}
	_renderLight(e, t, n, r = !1) {
		let i = `light-${n.channel}`, a = (e) => this._updateLight(n.channel, e), o = (e, t, n, r) => Cr(e.target.valueAsNumber, t, n, r), s = e.max_effect_speed;
		return b`
			<fieldset class="light" data-channel=${n.channel}>
				<legend>${t}</legend>
				<div class="field">
					<label for="${i}-brightness">${E.editBrightness}</label>
					<div class="inline">
						<input
							id="${i}-brightness"
							class="brightness"
							type="range"
							min="0"
							max="255"
							.value=${k(String(n.brightness))}
							@input=${(e) => a({ brightness: o(e, 0, 255, n.brightness) })}
						/>
						<input
							type="number"
							class="brightness-number"
							aria-label=${E.editBrightness}
							min="0"
							max="255"
							.value=${k(String(n.brightness))}
							@change=${(e) => a({ brightness: o(e, 0, 255, n.brightness) })}
						/>
					</div>
				</div>
				${r ? b`<p class="secondary scene-hint">${E.editSceneHint}</p>` : this._renderColor(i, n, a, o)}
				<div class="field">
					<label for="${i}-mode">${E.editEffect}</label>
					<div class="inline">
						<select
							id="${i}-mode"
							class="mode"
							.value=${k(String(n.effect_mode))}
							@change=${(e) => a({ effect_mode: Number(e.target.value) })}
						>
							${e.light_modes.map((e, t) => b`<option
									value=${t + 1}
									?selected=${n.effect_mode === t + 1}
								>
									${e}
								</option>`)}
						</select>
					</div>
				</div>
				${br(e, n.effect_mode) ? b`<div class="field">
								<label for="${i}-speed">${E.editSpeed}</label>
								<div class="inline">
									<span class="secondary speed-end">${E.speedSlower}</span>
									<input
										id="${i}-speed"
										class="speed"
										type="range"
										title=${E.speedTitle}
										min="0"
										max=${s}
										.value=${k(String(n.effect_speed))}
										@input=${(e) => a({ effect_speed: o(e, 0, s, n.effect_speed) })}
									/>
									<span class="secondary speed-end">${E.speedFaster}</span>
									<input
										type="number"
										class="speed-number"
										aria-label=${E.editSpeed}
										min="0"
										max=${s}
										.value=${k(String(n.effect_speed))}
										@change=${(e) => a({ effect_speed: o(e, 0, s, n.effect_speed) })}
									/>
								</div>
							</div>` : x}
				${r ? x : b`<div class="field">
								<span></span>
								<label class="check">
									<input
										type="checkbox"
										class="cycle"
										.checked=${n.color_cycle}
										@change=${(e) => a({ color_cycle: e.target.checked })}
									/>
									${E.editColorCycle}
								</label>
							</div>`}
			</fieldset>
		`;
	}
	_renderColor(e, t, n, r) {
		return b`
				<div class="field">
					<label for="${e}-color">${E.editColor}</label>
					<div class="inline rgb">
						<input
							id="${e}-color"
							class="color"
							type="color"
							.value=${k(xr(t.rgb))}
							@input=${(e) => {
			let t = Sr(e.target.value);
			t && n({ rgb: t });
		}}
						/>
						${[
			"R",
			"G",
			"B"
		].map((e, i) => b`<label>
								${e}
								<input
									type="number"
									class="rgb-${e.toLowerCase()}"
									min="0"
									max="255"
									.value=${k(String(t.rgb[i]))}
									@change=${(e) => {
			let a = [...t.rgb];
			a[i] = r(e, 0, 255, t.rgb[i]), n({ rgb: a });
		}}
								/>
							</label>`)}
					</div>
				</div>
		`;
	}
	_update(e) {
		this._draft && (this._draft = {
			...this._draft,
			...e
		}, this._error = void 0);
	}
	_toggleMovement(e) {
		this._draft && this.profile && this._update({ movements: mr(this.profile, this._draft.movements, e) });
	}
	_updateLight(e, t) {
		this._draft && this._update({ lights: this._draft.lights.map((n) => n.channel === e ? {
			...n,
			...t
		} : n) });
	}
	_reload() {
		this.file && (this._editing = this.file, this._base = pr(this.file), this._draft = pr(this.file), this._error = void 0, this._resetJaw(this.file));
	}
	_preview() {
		this.dispatchEvent(new CustomEvent(this.playing ? "sk-preview-stop" : "sk-preview", {
			detail: { file: this.file ?? this._editing },
			bubbles: !0,
			composed: !0
		}));
	}
	async _save() {
		let e = this._editing;
		if (!e || !this._base || !this._draft || !this.save || this._saving) return;
		let t = _r(this._base, this._draft), n = this._jawPending ? this._jaw : void 0;
		if (vr(t) || n) {
			this._saving = !0, this._error = void 0;
			try {
				vr(t) && await this.save(e, t), n && this.applyJaw && await this.applyJaw(this.file ?? e, n), this._editing === e && this.close();
			} catch (t) {
				this._editing === e ? this._error = T(t) : this.dispatchEvent(new CustomEvent("hass-notification", {
					detail: { message: E.editFailedFor(e.name, T(t)) },
					bubbles: !0,
					composed: !0
				}));
			} finally {
				this._saving = !1;
			}
		}
	}
	_cancel() {
		this.close();
	}
	_onCancel(e) {
		this._saving && e.preventDefault();
	}
	_onClose() {
		this._dialog?.open || this._forget();
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this.close();
	}
};
O([C({ attribute: !1 })], j.prototype, "profile", void 0), O([C({ attribute: !1 })], j.prototype, "file", void 0), O([C({ attribute: !1 })], j.prototype, "save", void 0), O([C({ attribute: !1 })], j.prototype, "jaw", void 0), O([C({ attribute: !1 })], j.prototype, "applyJaw", void 0), O([C({ attribute: !1 })], j.prototype, "readOnlyReason", void 0), O([C({ type: Boolean })], j.prototype, "playing", void 0), O([w()], j.prototype, "_editing", void 0), O([w()], j.prototype, "_base", void 0), O([w()], j.prototype, "_draft", void 0), O([w()], j.prototype, "_saving", void 0), O([w()], j.prototype, "_error", void 0), O([w()], j.prototype, "_jawBase", void 0), O([w()], j.prototype, "_jaw", void 0), O([w()], j.prototype, "_applying", void 0), O([w()], j.prototype, "_jawError", void 0), O([qe("dialog")], j.prototype, "_dialog", void 0);
// node_modules/lit-html/directives/repeat.js
var wr = (e, t, n) => {
	let r = /* @__PURE__ */ new Map();
	for (let i = t; i <= n; i++) r.set(e[i], i);
	return r;
}, Tr = $t(class extends en {
	constructor(e) {
		if (super(e), e.type !== Qt.CHILD) throw Error("repeat() can only be used in text expressions");
	}
	dt(e, t, n) {
		let r;
		n === void 0 ? n = t : t !== void 0 && (r = t);
		let i = [], a = [], o = 0;
		for (let t of e) i[o] = r ? r(t, o) : o, a[o] = n(t, o), o++;
		return {
			values: a,
			keys: i
		};
	}
	render(e, t, n) {
		return this.dt(e, t, n).values;
	}
	update(e, [t, n, r]) {
		let i = un(e), { values: a, keys: o } = this.dt(t, n, r);
		if (!Array.isArray(i)) return this.ut = o, a;
		let s = this.ut ??= [], c = [], l, u, d = 0, f = i.length - 1, p = 0, m = a.length - 1;
		for (; d <= f && p <= m;) if (i[d] === null) d++;
		else if (i[f] === null) f--;
		else if (s[d] === o[p]) c[p] = sn(i[d], a[p]), d++, p++;
		else if (s[f] === o[m]) c[m] = sn(i[f], a[m]), f--, m--;
		else if (s[d] === o[m]) c[m] = sn(i[d], a[m]), on(e, c[m + 1], i[d]), d++, m--;
		else if (s[f] === o[p]) c[p] = sn(i[f], a[p]), on(e, i[d], i[f]), f--, p++;
		else if (l === void 0 && (l = wr(o, p, m), u = wr(s, d, f)), l.has(s[d])) {
			if (l.has(s[f])) {
				let t = u.get(o[p]), n = t === void 0 ? null : i[t];
				if (n === null) {
					let t = on(e, i[d]);
					sn(t, a[p]), c[p] = t;
				} else c[p] = sn(n, a[p]), on(e, i[d], n), i[t] = null;
				p++;
			} else dn(i[f]), f--;
		} else dn(i[d]), d++;
		for (; p <= m;) {
			let t = on(e, c[m + 1]);
			sn(t, a[p]), c[p++] = t;
		}
		for (; d <= f;) {
			let e = i[d++];
			e !== null && dn(e);
		}
		return this.ut = o, ln(e, c), Te;
	}
});
// node_modules/sortablejs/modular/sortable.esm.js
function Er(e, t, n) {
	return (t = Nr(t)) in e ? Object.defineProperty(e, t, {
		value: n,
		enumerable: !0,
		configurable: !0,
		writable: !0
	}) : e[t] = n, e;
}
function Dr() {
	return Dr = Object.assign ? Object.assign.bind() : function(e) {
		for (var t = 1; t < arguments.length; t++) {
			var n = arguments[t];
			for (var r in n) ({}).hasOwnProperty.call(n, r) && (e[r] = n[r]);
		}
		return e;
	}, Dr.apply(null, arguments);
}
function Or(e, t) {
	var n = Object.keys(e);
	if (Object.getOwnPropertySymbols) {
		var r = Object.getOwnPropertySymbols(e);
		t && (r = r.filter(function(t) {
			return Object.getOwnPropertyDescriptor(e, t).enumerable;
		})), n.push.apply(n, r);
	}
	return n;
}
function kr(e) {
	for (var t = 1; t < arguments.length; t++) {
		var n = arguments[t] == null ? {} : arguments[t];
		t % 2 ? Or(Object(n), !0).forEach(function(t) {
			Er(e, t, n[t]);
		}) : Object.getOwnPropertyDescriptors ? Object.defineProperties(e, Object.getOwnPropertyDescriptors(n)) : Or(Object(n)).forEach(function(t) {
			Object.defineProperty(e, t, Object.getOwnPropertyDescriptor(n, t));
		});
	}
	return e;
}
function Ar(e, t) {
	if (e == null) return {};
	var n, r, i = jr(e, t);
	if (Object.getOwnPropertySymbols) {
		var a = Object.getOwnPropertySymbols(e);
		for (r = 0; r < a.length; r++) n = a[r], t.indexOf(n) === -1 && {}.propertyIsEnumerable.call(e, n) && (i[n] = e[n]);
	}
	return i;
}
function jr(e, t) {
	if (e == null) return {};
	var n = {};
	for (var r in e) if ({}.hasOwnProperty.call(e, r)) {
		if (t.indexOf(r) !== -1) continue;
		n[r] = e[r];
	}
	return n;
}
function Mr(e, t) {
	if (typeof e != "object" || !e) return e;
	var n = e[Symbol.toPrimitive];
	if (n !== void 0) {
		var r = n.call(e, t || "default");
		if (typeof r != "object") return r;
		throw TypeError("@@toPrimitive must return a primitive value.");
	}
	return (t === "string" ? String : Number)(e);
}
function Nr(e) {
	var t = Mr(e, "string");
	return typeof t == "symbol" ? t : t + "";
}
function Pr(e) {
	"@babel/helpers - typeof";
	return Pr = typeof Symbol == "function" && typeof Symbol.iterator == "symbol" ? function(e) {
		return typeof e;
	} : function(e) {
		return e && typeof Symbol == "function" && e.constructor === Symbol && e !== Symbol.prototype ? "symbol" : typeof e;
	}, Pr(e);
}
var Fr = "1.15.7";
function Ir(e) {
	if (typeof window < "u" && window.navigator) return !!/*@__PURE__*/ navigator.userAgent.match(e);
}
var Lr = Ir(/(?:Trident.*rv[ :]?11\.|msie|iemobile|Windows Phone)/i), Rr = Ir(/Edge/i), zr = Ir(/firefox/i), Br = Ir(/safari/i) && !Ir(/chrome/i) && !Ir(/android/i), Vr = Ir(/iP(ad|od|hone)/i), Hr = Ir(/chrome/i) && Ir(/android/i), Ur = {
	capture: !1,
	passive: !1
};
function M(e, t, n) {
	e.addEventListener(t, n, !Lr && Ur);
}
function N(e, t, n) {
	e.removeEventListener(t, n, !Lr && Ur);
}
function Wr(e, t) {
	if (t) {
		if (t[0] === ">" && (t = t.substring(1)), e) try {
			if (e.matches) return e.matches(t);
			if (e.msMatchesSelector) return e.msMatchesSelector(t);
			if (e.webkitMatchesSelector) return e.webkitMatchesSelector(t);
		} catch {
			return !1;
		}
		return !1;
	}
}
function Gr(e) {
	return e.host && e !== document && e.host.nodeType && e.host !== e ? e.host : e.parentNode;
}
function Kr(e, t, n, r) {
	if (e) {
		n ||= document;
		do {
			if (t != null && (t[0] === ">" ? e.parentNode === n && Wr(e, t) : Wr(e, t)) || r && e === n) return e;
			if (e === n) break;
		} while (e = Gr(e));
	}
	return null;
}
var qr = /\s+/g;
function P(e, t, n) {
	e && t && (e.classList ? e.classList[n ? "add" : "remove"](t) : e.className = ((" " + e.className + " ").replace(qr, " ").replace(" " + t + " ", " ") + (n ? " " + t : "")).replace(qr, " "));
}
function F(e, t, n) {
	var r = e && e.style;
	if (r) {
		if (n === void 0) return document.defaultView && document.defaultView.getComputedStyle ? n = document.defaultView.getComputedStyle(e, "") : e.currentStyle && (n = e.currentStyle), t === void 0 ? n : n[t];
		!(t in r) && t.indexOf("webkit") === -1 && (t = "-webkit-" + t), r[t] = n + (typeof n == "string" ? "" : "px");
	}
}
function Jr(e, t) {
	var n = "";
	if (typeof e == "string") n = e;
	else do {
		var r = F(e, "transform");
		r && r !== "none" && (n = r + " " + n);
	} while (!t && (e = e.parentNode));
	var i = window.DOMMatrix || window.WebKitCSSMatrix || window.CSSMatrix || window.MSCSSMatrix;
	return i && new i(n);
}
function Yr(e, t, n) {
	if (e) {
		var r = e.getElementsByTagName(t), i = 0, a = r.length;
		if (n) for (; i < a; i++) n(r[i], i);
		return r;
	}
	return [];
}
function Xr() {
	return document.scrollingElement || document.documentElement;
}
function I(e, t, n, r, i) {
	if (e.getBoundingClientRect || e === window) {
		var a, o, s, c, l, u, d;
		if (e !== window && e.parentNode && e !== Xr() ? (a = e.getBoundingClientRect(), o = a.top, s = a.left, c = a.bottom, l = a.right, u = a.height, d = a.width) : (o = 0, s = 0, c = window.innerHeight, l = window.innerWidth, u = window.innerHeight, d = window.innerWidth), (t || n) && e !== window && (i ||= e.parentNode, !Lr)) do
			if (i && i.getBoundingClientRect && (F(i, "transform") !== "none" || n && F(i, "position") !== "static")) {
				var f = i.getBoundingClientRect();
				o -= f.top + parseInt(F(i, "border-top-width")), s -= f.left + parseInt(F(i, "border-left-width")), c = o + a.height, l = s + a.width;
				break;
			}
		while (i = i.parentNode);
		if (r && e !== window) {
			var p = Jr(i || e), m = p && p.a, h = p && p.d;
			p && (o /= h, s /= m, d /= m, u /= h, c = o + u, l = s + d);
		}
		return {
			top: o,
			left: s,
			bottom: c,
			right: l,
			width: d,
			height: u
		};
	}
}
function Zr(e, t, n) {
	for (var r = ri(e, !0), i = I(e)[t]; r;) {
		var a = I(r)[n], o = void 0;
		if (o = n === "top" || n === "left" ? i >= a : i <= a, !o) return r;
		if (r === Xr()) break;
		r = ri(r, !1);
	}
	return !1;
}
function Qr(e, t, n, r) {
	for (var i = 0, a = 0, o = e.children; a < o.length;) {
		if (o[a].style.display !== "none" && o[a] !== J.ghost && (r || o[a] !== J.dragged) && Kr(o[a], n.draggable, e, !1)) {
			if (i === t) return o[a];
			i++;
		}
		a++;
	}
	return null;
}
function $r(e, t) {
	for (var n = e.lastElementChild; n && (n === J.ghost || F(n, "display") === "none" || t && !Wr(n, t));) n = n.previousElementSibling;
	return n || null;
}
function ei(e, t) {
	var n = 0;
	if (!e || !e.parentNode) return -1;
	for (; e = e.previousElementSibling;) e.nodeName.toUpperCase() !== "TEMPLATE" && e !== J.clone && (!t || Wr(e, t)) && n++;
	return n;
}
function ti(e) {
	var t = 0, n = 0, r = Xr();
	if (e) do {
		var i = Jr(e), a = i.a, o = i.d;
		t += e.scrollLeft * a, n += e.scrollTop * o;
	} while (e !== r && (e = e.parentNode));
	return [t, n];
}
function ni(e, t) {
	for (var n in e) if (e.hasOwnProperty(n)) {
		for (var r in t) if (t.hasOwnProperty(r) && t[r] === e[n][r]) return Number(n);
	}
	return -1;
}
function ri(e, t) {
	if (!e || !e.getBoundingClientRect) return Xr();
	var n = e, r = !1;
	do
		if (n.clientWidth < n.scrollWidth || n.clientHeight < n.scrollHeight) {
			var i = F(n);
			if (n.clientWidth < n.scrollWidth && (i.overflowX == "auto" || i.overflowX == "scroll") || n.clientHeight < n.scrollHeight && (i.overflowY == "auto" || i.overflowY == "scroll")) {
				if (!n.getBoundingClientRect || n === document.body) return Xr();
				if (r || t) return n;
				r = !0;
			}
		}
	while (n = n.parentNode);
	return Xr();
}
function ii(e, t) {
	if (e && t) for (var n in t) t.hasOwnProperty(n) && (e[n] = t[n]);
	return e;
}
function ai(e, t) {
	return Math.round(e.top) === Math.round(t.top) && Math.round(e.left) === Math.round(t.left) && Math.round(e.height) === Math.round(t.height) && Math.round(e.width) === Math.round(t.width);
}
var oi;
function si(e, t) {
	return function() {
		if (!oi) {
			var n = arguments, r = this;
			n.length === 1 ? e.call(r, n[0]) : e.apply(r, n), oi = setTimeout(function() {
				oi = void 0;
			}, t);
		}
	};
}
function ci() {
	clearTimeout(oi), oi = void 0;
}
function li(e, t, n) {
	e.scrollLeft += t, e.scrollTop += n;
}
function ui(e) {
	var t = window.Polymer, n = window.jQuery || window.Zepto;
	return t && t.dom ? t.dom(e).cloneNode(!0) : n ? n(e).clone(!0)[0] : e.cloneNode(!0);
}
function di(e, t, n) {
	var r = {};
	return Array.from(e.children).forEach(function(i) {
		if (Kr(i, t.draggable, e, !1) && !i.animated && i !== n) {
			var a = I(i);
			r.left = Math.min(r.left ?? Infinity, a.left), r.top = Math.min(r.top ?? Infinity, a.top), r.right = Math.max(r.right ?? -Infinity, a.right), r.bottom = Math.max(r.bottom ?? -Infinity, a.bottom);
		}
	}), r.width = r.right - r.left, r.height = r.bottom - r.top, r.x = r.left, r.y = r.top, r;
}
var L = "Sortable" + (/* @__PURE__ */ new Date()).getTime();
function fi() {
	var e = [], t;
	return {
		captureAnimationState: function() {
			e = [], this.options.animation && [].slice.call(this.el.children).forEach(function(t) {
				if (F(t, "display") !== "none" && t !== J.ghost) {
					e.push({
						target: t,
						rect: I(t)
					});
					var n = kr({}, e[e.length - 1].rect);
					if (t.thisAnimationDuration) {
						var r = Jr(t, !0);
						r && (n.top -= r.f, n.left -= r.e);
					}
					t.fromRect = n;
				}
			});
		},
		addAnimationState: function(t) {
			e.push(t);
		},
		removeAnimationState: function(t) {
			e.splice(ni(e, { target: t }), 1);
		},
		animateAll: function(n) {
			var r = this;
			if (!this.options.animation) clearTimeout(t), typeof n == "function" && n();
			else {
				var i = !1, a = 0;
				e.forEach(function(e) {
					var t = 0, n = e.target, o = n.fromRect, s = I(n), c = n.prevFromRect, l = n.prevToRect, u = e.rect, d = Jr(n, !0);
					d && (s.top -= d.f, s.left -= d.e), n.toRect = s, n.thisAnimationDuration && ai(c, s) && !ai(o, s) && (u.top - s.top) / (u.left - s.left) === (o.top - s.top) / (o.left - s.left) && (t = mi(u, c, l, r.options)), ai(s, o) || (n.prevFromRect = o, n.prevToRect = s, t ||= r.options.animation, r.animate(n, u, s, t)), t && (i = !0, a = Math.max(a, t), clearTimeout(n.animationResetTimer), n.animationResetTimer = setTimeout(function() {
						n.animationTime = 0, n.prevFromRect = null, n.fromRect = null, n.prevToRect = null, n.thisAnimationDuration = null;
					}, t), n.thisAnimationDuration = t);
				}), clearTimeout(t), i ? t = setTimeout(function() {
					typeof n == "function" && n();
				}, a) : typeof n == "function" && n(), e = [];
			}
		},
		animate: function(e, t, n, r) {
			if (r) {
				F(e, "transition", ""), F(e, "transform", "");
				var i = Jr(this.el), a = i && i.a, o = i && i.d, s = (t.left - n.left) / (a || 1), c = (t.top - n.top) / (o || 1);
				e.animatingX = !!s, e.animatingY = !!c, F(e, "transform", "translate3d(" + s + "px," + c + "px,0)"), this.forRepaintDummy = pi(e), F(e, "transition", "transform " + r + "ms" + (this.options.easing ? " " + this.options.easing : "")), F(e, "transform", "translate3d(0,0,0)"), typeof e.animated == "number" && clearTimeout(e.animated), e.animated = setTimeout(function() {
					F(e, "transition", ""), F(e, "transform", ""), e.animated = !1, e.animatingX = !1, e.animatingY = !1;
				}, r);
			}
		}
	};
}
function pi(e) {
	return e.offsetWidth;
}
function mi(e, t, n, r) {
	return Math.sqrt((t.top - e.top) ** 2 + (t.left - e.left) ** 2) / Math.sqrt((t.top - n.top) ** 2 + (t.left - n.left) ** 2) * r.animation;
}
var hi = [], gi = { initializeByDefault: !0 }, _i = {
	mount: function(e) {
		for (var t in gi) gi.hasOwnProperty(t) && !(t in e) && (e[t] = gi[t]);
		hi.forEach(function(t) {
			if (t.pluginName === e.pluginName) throw `Sortable: Cannot mount plugin ${e.pluginName} more than once`;
		}), hi.push(e);
	},
	pluginEvent: function(e, t, n) {
		var r = this;
		this.eventCanceled = !1, n.cancel = function() {
			r.eventCanceled = !0;
		};
		var i = e + "Global";
		hi.forEach(function(r) {
			t[r.pluginName] && (t[r.pluginName][i] && t[r.pluginName][i](kr({ sortable: t }, n)), t.options[r.pluginName] && t[r.pluginName][e] && t[r.pluginName][e](kr({ sortable: t }, n)));
		});
	},
	initializePlugins: function(e, t, n, r) {
		for (var i in hi.forEach(function(r) {
			var i = r.pluginName;
			if (e.options[i] || r.initializeByDefault) {
				var a = new r(e, t, e.options);
				a.sortable = e, a.options = e.options, e[i] = a, Dr(n, a.defaults);
			}
		}), e.options) if (e.options.hasOwnProperty(i)) {
			var a = this.modifyOption(e, i, e.options[i]);
			a !== void 0 && (e.options[i] = a);
		}
	},
	getEventProperties: function(e, t) {
		var n = {};
		return hi.forEach(function(r) {
			typeof r.eventProperties == "function" && Dr(n, r.eventProperties.call(t[r.pluginName], e));
		}), n;
	},
	modifyOption: function(e, t, n) {
		var r;
		return hi.forEach(function(i) {
			e[i.pluginName] && i.optionListeners && typeof i.optionListeners[t] == "function" && (r = i.optionListeners[t].call(e[i.pluginName], n));
		}), r;
	}
};
function vi(e) {
	var t = e.sortable, n = e.rootEl, r = e.name, i = e.targetEl, a = e.cloneEl, o = e.toEl, s = e.fromEl, c = e.oldIndex, l = e.newIndex, u = e.oldDraggableIndex, d = e.newDraggableIndex, f = e.originalEvent, p = e.putSortable, m = e.extraEventProperties;
	if (t ||= n && n[L], t) {
		var h, ee = t.options, g = "on" + r.charAt(0).toUpperCase() + r.substr(1);
		window.CustomEvent && !Lr && !Rr ? h = new CustomEvent(r, {
			bubbles: !0,
			cancelable: !0
		}) : (h = document.createEvent("Event"), h.initEvent(r, !0, !0)), h.to = o || n, h.from = s || n, h.item = i || n, h.clone = a, h.oldIndex = c, h.newIndex = l, h.oldDraggableIndex = u, h.newDraggableIndex = d, h.originalEvent = f, h.pullMode = p ? p.lastPutMode : void 0;
		var te = kr(kr({}, m), _i.getEventProperties(r, t));
		for (var _ in te) h[_] = te[_];
		n && n.dispatchEvent(h), ee[g] && ee[g].call(t, h);
	}
}
var yi = ["evt"], R = function(e, t) {
	var n = arguments.length > 2 && arguments[2] !== void 0 ? arguments[2] : {}, r = n.evt, i = Ar(n, yi);
	_i.pluginEvent.bind(J)(e, t, kr({
		dragEl: B,
		parentEl: V,
		ghostEl: H,
		rootEl: U,
		nextEl: bi,
		lastDownEl: xi,
		cloneEl: W,
		cloneHidden: Si,
		dragStarted: Ii,
		putSortable: K,
		activeSortable: J.active,
		originalEvent: r,
		oldIndex: Ci,
		oldDraggableIndex: wi,
		newIndex: G,
		newDraggableIndex: Ti,
		hideGhostForTarget: ea,
		unhideGhostForTarget: ta,
		cloneNowHidden: function() {
			Si = !0;
		},
		cloneNowShown: function() {
			Si = !1;
		},
		dispatchSortableEvent: function(e) {
			z({
				sortable: t,
				name: e,
				originalEvent: r
			});
		}
	}, i));
};
function z(e) {
	vi(kr({
		putSortable: K,
		cloneEl: W,
		targetEl: B,
		rootEl: U,
		oldIndex: Ci,
		oldDraggableIndex: wi,
		newIndex: G,
		newDraggableIndex: Ti
	}, e));
}
var B, V, H, U, bi, xi, W, Si, Ci, G, wi, Ti, Ei, K, Di = !1, Oi = !1, ki = [], Ai, ji, Mi, Ni, Pi, Fi, Ii, Li, Ri, zi = !1, Bi = !1, Vi, q, Hi = [], Ui = !1, Wi = [], Gi = typeof document < "u", Ki = Vr, qi = Rr || Lr ? "cssFloat" : "float", Ji = Gi && !Hr && !Vr && "draggable" in document.createElement("div"), Yi = function() {
	if (Gi) {
		if (Lr) return !1;
		var e = document.createElement("x");
		return e.style.cssText = "pointer-events:auto", e.style.pointerEvents === "auto";
	}
}(), Xi = function(e, t) {
	var n = F(e), r = parseInt(n.width) - parseInt(n.paddingLeft) - parseInt(n.paddingRight) - parseInt(n.borderLeftWidth) - parseInt(n.borderRightWidth), i = Qr(e, 0, t), a = Qr(e, 1, t), o = i && F(i), s = a && F(a), c = o && parseInt(o.marginLeft) + parseInt(o.marginRight) + I(i).width, l = s && parseInt(s.marginLeft) + parseInt(s.marginRight) + I(a).width;
	if (n.display === "flex") return n.flexDirection === "column" || n.flexDirection === "column-reverse" ? "vertical" : "horizontal";
	if (n.display === "grid") return n.gridTemplateColumns.split(" ").length <= 1 ? "vertical" : "horizontal";
	if (i && o.float && o.float !== "none") {
		var u = o.float === "left" ? "left" : "right";
		return a && (s.clear === "both" || s.clear === u) ? "vertical" : "horizontal";
	}
	return i && (o.display === "block" || o.display === "flex" || o.display === "table" || o.display === "grid" || c >= r && n[qi] === "none" || a && n[qi] === "none" && c + l > r) ? "vertical" : "horizontal";
}, Zi = function(e, t, n) {
	var r = n ? e.left : e.top, i = n ? e.right : e.bottom, a = n ? e.width : e.height, o = n ? t.left : t.top, s = n ? t.right : t.bottom, c = n ? t.width : t.height;
	return r === o || i === s || r + a / 2 === o + c / 2;
}, Qi = function(e, t) {
	var n;
	return ki.some(function(r) {
		var i = r[L].options.emptyInsertThreshold;
		if (i && !$r(r)) {
			var a = I(r), o = e >= a.left - i && e <= a.right + i, s = t >= a.top - i && t <= a.bottom + i;
			if (o && s) return n = r;
		}
	}), n;
}, $i = function(e) {
	function t(e, n) {
		return function(r, i, a, o) {
			var s = r.options.group.name && i.options.group.name && r.options.group.name === i.options.group.name;
			if (e == null && (n || s)) return !0;
			if (e == null || e === !1) return !1;
			if (n && e === "clone") return e;
			if (typeof e == "function") return t(e(r, i, a, o), n)(r, i, a, o);
			var c = (n ? r : i).options.group.name;
			return e === !0 || typeof e == "string" && e === c || e.join && e.indexOf(c) > -1;
		};
	}
	var n = {}, r = e.group;
	r && Pr(r) == "object" || (r = { name: r }), n.name = r.name, n.checkPull = t(r.pull, !0), n.checkPut = t(r.put), n.revertClone = r.revertClone, e.group = n;
}, ea = function() {
	!Yi && H && F(H, "display", "none");
}, ta = function() {
	!Yi && H && F(H, "display", "");
};
Gi && !Hr && document.addEventListener("click", function(e) {
	if (Oi) return e.preventDefault(), e.stopPropagation && e.stopPropagation(), e.stopImmediatePropagation && e.stopImmediatePropagation(), Oi = !1, !1;
}, !0);
var na = function(e) {
	if (B) {
		e = e.touches ? e.touches[0] : e;
		var t = Qi(e.clientX, e.clientY);
		if (t) {
			var n = {};
			for (var r in e) e.hasOwnProperty(r) && (n[r] = e[r]);
			n.target = n.rootEl = t, n.preventDefault = void 0, n.stopPropagation = void 0, t[L]._onDragOver(n);
		}
	}
}, ra = function(e) {
	B && B.parentNode[L]._isOutsideThisEl(e.target);
};
function J(e, t) {
	if (!(e && e.nodeType && e.nodeType === 1)) throw `Sortable: \`el\` must be an HTMLElement, not ${{}.toString.call(e)}`;
	this.el = e, this.options = t = Dr({}, t), e[L] = this;
	var n = {
		group: null,
		sort: !0,
		disabled: !1,
		store: null,
		handle: null,
		draggable: /^[uo]l$/i.test(e.nodeName) ? ">li" : ">*",
		swapThreshold: 1,
		invertSwap: !1,
		invertedSwapThreshold: null,
		removeCloneOnHide: !0,
		direction: function() {
			return Xi(e, this.options);
		},
		ghostClass: "sortable-ghost",
		chosenClass: "sortable-chosen",
		dragClass: "sortable-drag",
		ignore: "a, img",
		filter: null,
		preventOnFilter: !0,
		animation: 0,
		easing: null,
		setData: function(e, t) {
			e.setData("Text", t.textContent);
		},
		dropBubble: !1,
		dragoverBubble: !1,
		dataIdAttr: "data-id",
		delay: 0,
		delayOnTouchOnly: !1,
		touchStartThreshold: (Number.parseInt ? Number : window).parseInt(window.devicePixelRatio, 10) || 1,
		forceFallback: !1,
		fallbackClass: "sortable-fallback",
		fallbackOnBody: !1,
		fallbackTolerance: 0,
		fallbackOffset: {
			x: 0,
			y: 0
		},
		supportPointer: J.supportPointer !== !1 && "PointerEvent" in window && (!Br || Vr),
		emptyInsertThreshold: 5
	};
	for (var r in _i.initializePlugins(this, e, n), n) !(r in t) && (t[r] = n[r]);
	for (var i in $i(t), this) i.charAt(0) === "_" && typeof this[i] == "function" && (this[i] = this[i].bind(this));
	this.nativeDraggable = !t.forceFallback && Ji, this.nativeDraggable && (this.options.touchStartThreshold = 1), t.supportPointer ? M(e, "pointerdown", this._onTapStart) : (M(e, "mousedown", this._onTapStart), M(e, "touchstart", this._onTapStart)), this.nativeDraggable && (M(e, "dragover", this), M(e, "dragenter", this)), ki.push(this.el), t.store && t.store.get && this.sort(t.store.get(this) || []), Dr(this, fi());
}
J.prototype = {
	constructor: J,
	_isOutsideThisEl: function(e) {
		!this.el.contains(e) && e !== this.el && (Li = null);
	},
	_getDirection: function(e, t) {
		return typeof this.options.direction == "function" ? this.options.direction.call(this, e, t, B) : this.options.direction;
	},
	_onTapStart: function(e) {
		if (e.cancelable) {
			var t = this, n = this.el, r = this.options, i = r.preventOnFilter, a = e.type, o = e.touches && e.touches[0] || e.pointerType && e.pointerType === "touch" && e, s = (o || e).target, c = e.target.shadowRoot && (e.path && e.path[0] || e.composedPath && e.composedPath()[0]) || s, l = r.filter;
			if (pa(n), !B && !(/mousedown|pointerdown/.test(a) && e.button !== 0 || r.disabled) && !c.isContentEditable && !(!this.nativeDraggable && Br && s && s.tagName.toUpperCase() === "SELECT") && (s = Kr(s, r.draggable, n, !1), !(s && s.animated) && xi !== s)) {
				if (Ci = ei(s), wi = ei(s, r.draggable), typeof l == "function") {
					if (l.call(this, e, s, this)) {
						z({
							sortable: t,
							rootEl: c,
							name: "filter",
							targetEl: s,
							toEl: n,
							fromEl: n
						}), R("filter", t, { evt: e }), i && e.preventDefault();
						return;
					}
				} else if (l && (l = l.split(",").some(function(r) {
					if (r = Kr(c, r.trim(), n, !1), r) return z({
						sortable: t,
						rootEl: r,
						name: "filter",
						targetEl: s,
						fromEl: n,
						toEl: n
					}), R("filter", t, { evt: e }), !0;
				}), l)) {
					i && e.preventDefault();
					return;
				}
				(!r.handle || Kr(c, r.handle, n, !1)) && this._prepareDragStart(e, o, s);
			}
		}
	},
	_prepareDragStart: function(e, t, n) {
		var r = this, i = r.el, a = r.options, o = i.ownerDocument, s;
		if (n && !B && n.parentNode === i) {
			var c = I(n);
			if (U = i, B = n, V = B.parentNode, bi = B.nextSibling, xi = n, Ei = a.group, J.dragged = B, Ai = {
				target: B,
				clientX: (t || e).clientX,
				clientY: (t || e).clientY
			}, Pi = Ai.clientX - c.left, Fi = Ai.clientY - c.top, this._lastX = (t || e).clientX, this._lastY = (t || e).clientY, B.style["will-change"] = "all", s = function() {
				R("delayEnded", r, { evt: e }), J.eventCanceled ? r._onDrop() : (r._disableDelayedDragEvents(), !zr && r.nativeDraggable && (B.draggable = !0), r._triggerDragStart(e, t), z({
					sortable: r,
					name: "choose",
					originalEvent: e
				}), P(B, a.chosenClass, !0));
			}, a.ignore.split(",").forEach(function(e) {
				Yr(B, e.trim(), oa);
			}), M(o, "dragover", na), M(o, "mousemove", na), M(o, "touchmove", na), a.supportPointer ? (M(o, "pointerup", r._onDrop), !this.nativeDraggable && M(o, "pointercancel", r._onDrop)) : (M(o, "mouseup", r._onDrop), M(o, "touchend", r._onDrop), M(o, "touchcancel", r._onDrop)), zr && this.nativeDraggable && (this.options.touchStartThreshold = 4, B.draggable = !0), R("delayStart", this, { evt: e }), a.delay && (!a.delayOnTouchOnly || t) && (!this.nativeDraggable || !(Rr || Lr))) {
				if (J.eventCanceled) {
					this._onDrop();
					return;
				}
				a.supportPointer ? (M(o, "pointerup", r._disableDelayedDrag), M(o, "pointercancel", r._disableDelayedDrag)) : (M(o, "mouseup", r._disableDelayedDrag), M(o, "touchend", r._disableDelayedDrag), M(o, "touchcancel", r._disableDelayedDrag)), M(o, "mousemove", r._delayedDragTouchMoveHandler), M(o, "touchmove", r._delayedDragTouchMoveHandler), a.supportPointer && M(o, "pointermove", r._delayedDragTouchMoveHandler), r._dragStartTimer = setTimeout(s, a.delay);
			} else s();
		}
	},
	_delayedDragTouchMoveHandler: function(e) {
		var t = e.touches ? e.touches[0] : e;
		Math.max(Math.abs(t.clientX - this._lastX), Math.abs(t.clientY - this._lastY)) >= Math.floor(this.options.touchStartThreshold / (this.nativeDraggable && window.devicePixelRatio || 1)) && this._disableDelayedDrag();
	},
	_disableDelayedDrag: function() {
		B && oa(B), clearTimeout(this._dragStartTimer), this._disableDelayedDragEvents();
	},
	_disableDelayedDragEvents: function() {
		var e = this.el.ownerDocument;
		N(e, "mouseup", this._disableDelayedDrag), N(e, "touchend", this._disableDelayedDrag), N(e, "touchcancel", this._disableDelayedDrag), N(e, "pointerup", this._disableDelayedDrag), N(e, "pointercancel", this._disableDelayedDrag), N(e, "mousemove", this._delayedDragTouchMoveHandler), N(e, "touchmove", this._delayedDragTouchMoveHandler), N(e, "pointermove", this._delayedDragTouchMoveHandler);
	},
	_triggerDragStart: function(e, t) {
		t ||= e.pointerType == "touch" && e, !this.nativeDraggable || t ? this.options.supportPointer ? M(document, "pointermove", this._onTouchMove) : t ? M(document, "touchmove", this._onTouchMove) : M(document, "mousemove", this._onTouchMove) : (M(B, "dragend", this), M(U, "dragstart", this._onDragStart));
		try {
			document.selection ? ma(function() {
				document.selection.empty();
			}) : window.getSelection().removeAllRanges();
		} catch {}
	},
	_dragStarted: function(e, t) {
		if (Di = !1, U && B) {
			R("dragStarted", this, { evt: t }), this.nativeDraggable && M(document, "dragover", ra);
			var n = this.options;
			!e && P(B, n.dragClass, !1), P(B, n.ghostClass, !0), J.active = this, e && this._appendGhost(), z({
				sortable: this,
				name: "start",
				originalEvent: t
			});
		} else this._nulling();
	},
	_emulateDragOver: function() {
		if (ji) {
			this._lastX = ji.clientX, this._lastY = ji.clientY, ea();
			for (var e = document.elementFromPoint(ji.clientX, ji.clientY), t = e; e && e.shadowRoot && (e = e.shadowRoot.elementFromPoint(ji.clientX, ji.clientY), e !== t);) t = e;
			if (B.parentNode[L]._isOutsideThisEl(e), t) do {
				if (t[L]) {
					var n = void 0;
					if (n = t[L]._onDragOver({
						clientX: ji.clientX,
						clientY: ji.clientY,
						target: e,
						rootEl: t
					}), n && !this.options.dragoverBubble) break;
				}
				e = t;
			} while (t = Gr(t));
			ta();
		}
	},
	_onTouchMove: function(e) {
		if (Ai) {
			var t = this.options, n = t.fallbackTolerance, r = t.fallbackOffset, i = e.touches ? e.touches[0] : e, a = H && Jr(H, !0), o = H && a && a.a, s = H && a && a.d, c = Ki && q && ti(q), l = (i.clientX - Ai.clientX + r.x) / (o || 1) + (c ? c[0] - Hi[0] : 0) / (o || 1), u = (i.clientY - Ai.clientY + r.y) / (s || 1) + (c ? c[1] - Hi[1] : 0) / (s || 1);
			if (!J.active && !Di) {
				if (n && Math.max(Math.abs(i.clientX - this._lastX), Math.abs(i.clientY - this._lastY)) < n) return;
				this._onDragStart(e, !0);
			}
			if (H) {
				a ? (a.e += l - (Mi || 0), a.f += u - (Ni || 0)) : a = {
					a: 1,
					b: 0,
					c: 0,
					d: 1,
					e: l,
					f: u
				};
				var d = `matrix(${a.a},${a.b},${a.c},${a.d},${a.e},${a.f})`;
				F(H, "webkitTransform", d), F(H, "mozTransform", d), F(H, "msTransform", d), F(H, "transform", d), Mi = l, Ni = u, ji = i;
			}
			e.cancelable && e.preventDefault();
		}
	},
	_appendGhost: function() {
		if (!H) {
			var e = this.options.fallbackOnBody ? document.body : U, t = I(B, !0, Ki, !0, e), n = this.options;
			if (Ki) {
				for (q = e; F(q, "position") === "static" && F(q, "transform") === "none" && q !== document;) q = q.parentNode;
				q !== document.body && q !== document.documentElement ? (q === document && (q = Xr()), t.top += q.scrollTop, t.left += q.scrollLeft) : q = Xr(), Hi = ti(q);
			}
			H = B.cloneNode(!0), P(H, n.ghostClass, !1), P(H, n.fallbackClass, !0), P(H, n.dragClass, !0), F(H, "transition", ""), F(H, "transform", ""), F(H, "box-sizing", "border-box"), F(H, "margin", 0), F(H, "top", t.top), F(H, "left", t.left), F(H, "width", t.width), F(H, "height", t.height), F(H, "opacity", "0.8"), F(H, "position", Ki ? "absolute" : "fixed"), F(H, "zIndex", "100000"), F(H, "pointerEvents", "none"), J.ghost = H, e.appendChild(H), F(H, "transform-origin", Pi / parseInt(H.style.width) * 100 + "% " + Fi / parseInt(H.style.height) * 100 + "%");
		}
	},
	_onDragStart: function(e, t) {
		var n = this, r = e.dataTransfer, i = n.options;
		R("dragStart", this, { evt: e }), J.eventCanceled ? this._onDrop() : (R("setupClone", this), J.eventCanceled || (W = ui(B), W.removeAttribute("id"), W.draggable = !1, W.style["will-change"] = "", this._hideClone(), P(W, this.options.chosenClass, !1), J.clone = W), n.cloneId = ma(function() {
			R("clone", n), J.eventCanceled || (n.options.removeCloneOnHide || U.insertBefore(W, B), n._hideClone(), z({
				sortable: n,
				name: "clone"
			}));
		}), !t && P(B, i.dragClass, !0), t ? (Oi = !0, n._loopId = setInterval(n._emulateDragOver, 50)) : (N(document, "mouseup", n._onDrop), N(document, "touchend", n._onDrop), N(document, "touchcancel", n._onDrop), r && (r.effectAllowed = "move", i.setData && i.setData.call(n, r, B)), M(document, "drop", n), F(B, "transform", "translateZ(0)")), Di = !0, n._dragStartId = ma(n._dragStarted.bind(n, t, e)), M(document, "selectstart", n), Ii = !0, window.getSelection().removeAllRanges(), Br && F(document.body, "user-select", "none"));
	},
	_onDragOver: function(e) {
		var t = this.el, n = e.target, r, i, a, o = this.options, s = o.group, c = J.active, l = Ei === s, u = o.sort, d = K || c, f, p = this, m = !1;
		if (Ui) return;
		function h(o, s) {
			R(o, p, kr({
				evt: e,
				isOwner: l,
				axis: f ? "vertical" : "horizontal",
				revert: a,
				dragRect: r,
				targetRect: i,
				canSort: u,
				fromSortable: d,
				target: n,
				completed: g,
				onMove: function(n, i) {
					return aa(U, t, B, r, n, I(n), e, i);
				},
				changed: te
			}, s));
		}
		function ee() {
			h("dragOverAnimationCapture"), p.captureAnimationState(), p !== d && d.captureAnimationState();
		}
		function g(r) {
			return h("dragOverCompleted", { insertion: r }), r && (l ? c._hideClone() : c._showClone(p), p !== d && (P(B, K ? K.options.ghostClass : c.options.ghostClass, !1), P(B, o.ghostClass, !0)), K !== p && p !== J.active ? K = p : p === J.active && K && (K = null), d === p && (p._ignoreWhileAnimating = n), p.animateAll(function() {
				h("dragOverAnimationComplete"), p._ignoreWhileAnimating = null;
			}), p !== d && (d.animateAll(), d._ignoreWhileAnimating = null)), (n === B && !B.animated || n === t && !n.animated) && (Li = null), !o.dragoverBubble && !e.rootEl && n !== document && (B.parentNode[L]._isOutsideThisEl(e.target), !r && na(e)), !o.dragoverBubble && e.stopPropagation && e.stopPropagation(), m = !0;
		}
		function te() {
			G = ei(B), Ti = ei(B, o.draggable), z({
				sortable: p,
				name: "change",
				toEl: t,
				newIndex: G,
				newDraggableIndex: Ti,
				originalEvent: e
			});
		}
		if (e.preventDefault !== void 0 && e.cancelable && e.preventDefault(), n = Kr(n, o.draggable, t, !0), h("dragOver"), J.eventCanceled) return m;
		if (B.contains(e.target) || n.animated && n.animatingX && n.animatingY || p._ignoreWhileAnimating === n) return g(!1);
		if (Oi = !1, c && !o.disabled && (l ? u || (a = V !== U) : K === this || (this.lastPutMode = Ei.checkPull(this, c, B, e)) && s.checkPut(this, c, B, e))) {
			if (f = this._getDirection(e, n) === "vertical", r = I(B), h("dragOverValid"), J.eventCanceled) return m;
			if (a) return V = U, ee(), this._hideClone(), h("revert"), J.eventCanceled || (bi ? U.insertBefore(B, bi) : U.appendChild(B)), g(!0);
			var _ = $r(t, o.draggable);
			if (!_ || la(e, f, this) && !_.animated) {
				if (_ === B) return g(!1);
				if (_ && t === e.target && (n = _), n && (i = I(n)), aa(U, t, B, r, n, i, e, !!n) !== !1) return ee(), _ && _.nextSibling ? t.insertBefore(B, _.nextSibling) : t.appendChild(B), V = t, te(), g(!0);
			} else if (_ && ca(e, f, this)) {
				var ne = Qr(t, 0, o, !0);
				if (ne === B) return g(!1);
				if (n = ne, i = I(n), aa(U, t, B, r, n, i, e, !1) !== !1) return ee(), t.insertBefore(B, ne), V = t, te(), g(!0);
			} else if (n.parentNode === t) {
				i = I(n);
				var re = 0, ie, ae = B.parentNode !== t, oe = !Zi(B.animated && B.toRect || r, n.animated && n.toRect || i, f), v = f ? "top" : "left", se = Zr(n, "top", "top") || Zr(B, "top", "top"), ce = se ? se.scrollTop : void 0;
				Li !== n && (ie = i[v], zi = !1, Bi = !oe && o.invertSwap || ae), re = ua(e, n, i, f, oe ? 1 : o.swapThreshold, o.invertedSwapThreshold == null ? o.swapThreshold : o.invertedSwapThreshold, Bi, Li === n);
				var le;
				if (re !== 0) {
					var y = ei(B);
					do
						y -= re, le = V.children[y];
					while (le && (F(le, "display") === "none" || le === H));
				}
				if (re === 0 || le === n) return g(!1);
				Li = n, Ri = re;
				var ue = n.nextElementSibling, de = !1;
				de = re === 1;
				var fe = aa(U, t, B, r, n, i, e, de);
				if (fe !== !1) return (fe === 1 || fe === -1) && (de = fe === 1), Ui = !0, setTimeout(sa, 30), ee(), de && !ue ? t.appendChild(B) : n.parentNode.insertBefore(B, de ? ue : n), se && li(se, 0, ce - se.scrollTop), V = B.parentNode, ie !== void 0 && !Bi && (Vi = Math.abs(ie - I(n)[v])), te(), g(!0);
			}
			if (t.contains(B)) return g(!1);
		}
		return !1;
	},
	_ignoreWhileAnimating: null,
	_offMoveEvents: function() {
		N(document, "mousemove", this._onTouchMove), N(document, "touchmove", this._onTouchMove), N(document, "pointermove", this._onTouchMove), N(document, "dragover", na), N(document, "mousemove", na), N(document, "touchmove", na);
	},
	_offUpEvents: function() {
		var e = this.el.ownerDocument;
		N(e, "mouseup", this._onDrop), N(e, "touchend", this._onDrop), N(e, "pointerup", this._onDrop), N(e, "pointercancel", this._onDrop), N(e, "touchcancel", this._onDrop), N(document, "selectstart", this);
	},
	_onDrop: function(e) {
		var t = this.el, n = this.options;
		G = ei(B), Ti = ei(B, n.draggable), R("drop", this, { evt: e }), V = B && B.parentNode, G = ei(B), Ti = ei(B, n.draggable), J.eventCanceled || (Di = !1, Bi = !1, zi = !1, clearInterval(this._loopId), clearTimeout(this._dragStartTimer), ha(this.cloneId), ha(this._dragStartId), this.nativeDraggable && (N(document, "drop", this), N(t, "dragstart", this._onDragStart)), this._offMoveEvents(), this._offUpEvents(), Br && F(document.body, "user-select", ""), F(B, "transform", ""), e && (Ii && (e.cancelable && e.preventDefault(), !n.dropBubble && e.stopPropagation()), H && H.parentNode && H.parentNode.removeChild(H), (U === V || K && K.lastPutMode !== "clone") && W && W.parentNode && W.parentNode.removeChild(W), B && (this.nativeDraggable && N(B, "dragend", this), oa(B), B.style["will-change"] = "", Ii && !Di && P(B, K ? K.options.ghostClass : this.options.ghostClass, !1), P(B, this.options.chosenClass, !1), z({
			sortable: this,
			name: "unchoose",
			toEl: V,
			newIndex: null,
			newDraggableIndex: null,
			originalEvent: e
		}), U === V ? G !== Ci && G >= 0 && (z({
			sortable: this,
			name: "update",
			toEl: V,
			originalEvent: e
		}), z({
			sortable: this,
			name: "sort",
			toEl: V,
			originalEvent: e
		})) : (G >= 0 && (z({
			rootEl: V,
			name: "add",
			toEl: V,
			fromEl: U,
			originalEvent: e
		}), z({
			sortable: this,
			name: "remove",
			toEl: V,
			originalEvent: e
		}), z({
			rootEl: V,
			name: "sort",
			toEl: V,
			fromEl: U,
			originalEvent: e
		}), z({
			sortable: this,
			name: "sort",
			toEl: V,
			originalEvent: e
		})), K && K.save()), J.active && ((G == null || G === -1) && (G = Ci, Ti = wi), z({
			sortable: this,
			name: "end",
			toEl: V,
			originalEvent: e
		}), this.save())))), this._nulling();
	},
	_nulling: function() {
		R("nulling", this), U = B = V = H = bi = W = xi = Si = Ai = ji = Ii = G = Ti = Ci = wi = Li = Ri = K = Ei = J.dragged = J.ghost = J.clone = J.active = null;
		var e = this.el;
		Wi.forEach(function(t) {
			e.contains(t) && (t.checked = !0);
		}), Wi.length = Mi = Ni = 0;
	},
	handleEvent: function(e) {
		switch (e.type) {
			case "drop":
			case "dragend":
				this._onDrop(e);
				break;
			case "dragenter":
			case "dragover":
				B && (this._onDragOver(e), ia(e));
				break;
			case "selectstart": e.preventDefault();
		}
	},
	toArray: function() {
		for (var e = [], t, n = this.el.children, r = 0, i = n.length, a = this.options; r < i; r++) t = n[r], Kr(t, a.draggable, this.el, !1) && e.push(t.getAttribute(a.dataIdAttr) || fa(t));
		return e;
	},
	sort: function(e, t) {
		var n = {}, r = this.el;
		this.toArray().forEach(function(e, t) {
			var i = r.children[t];
			Kr(i, this.options.draggable, r, !1) && (n[e] = i);
		}, this), t && this.captureAnimationState(), e.forEach(function(e) {
			n[e] && (r.removeChild(n[e]), r.appendChild(n[e]));
		}), t && this.animateAll();
	},
	save: function() {
		var e = this.options.store;
		e && e.set && e.set(this);
	},
	closest: function(e, t) {
		return Kr(e, t || this.options.draggable, this.el, !1);
	},
	option: function(e, t) {
		var n = this.options;
		if (t === void 0) return n[e];
		var r = _i.modifyOption(this, e, t);
		n[e] = r === void 0 ? t : r, e === "group" && $i(n);
	},
	destroy: function() {
		R("destroy", this);
		var e = this.el;
		e[L] = null, N(e, "mousedown", this._onTapStart), N(e, "touchstart", this._onTapStart), N(e, "pointerdown", this._onTapStart), this.nativeDraggable && (N(e, "dragover", this), N(e, "dragenter", this)), Array.prototype.forEach.call(e.querySelectorAll("[draggable]"), function(e) {
			e.removeAttribute("draggable");
		}), this._onDrop(), this._disableDelayedDragEvents(), ki.splice(ki.indexOf(this.el), 1), this.el = e = null;
	},
	_hideClone: function() {
		if (!Si) {
			if (R("hideClone", this), J.eventCanceled) return;
			F(W, "display", "none"), this.options.removeCloneOnHide && W.parentNode && W.parentNode.removeChild(W), Si = !0;
		}
	},
	_showClone: function(e) {
		if (e.lastPutMode !== "clone") this._hideClone();
		else if (Si) {
			if (R("showClone", this), J.eventCanceled) return;
			B.parentNode == U && !this.options.group.revertClone ? U.insertBefore(W, B) : bi ? U.insertBefore(W, bi) : U.appendChild(W), this.options.group.revertClone && this.animate(B, W), F(W, "display", ""), Si = !1;
		}
	}
};
function ia(e) {
	e.dataTransfer && (e.dataTransfer.dropEffect = "move"), e.cancelable && e.preventDefault();
}
function aa(e, t, n, r, i, a, o, s) {
	var c, l = e[L], u = l.options.onMove, d;
	return window.CustomEvent && !Lr && !Rr ? c = new CustomEvent("move", {
		bubbles: !0,
		cancelable: !0
	}) : (c = document.createEvent("Event"), c.initEvent("move", !0, !0)), c.to = t, c.from = e, c.dragged = n, c.draggedRect = r, c.related = i || t, c.relatedRect = a || I(t), c.willInsertAfter = s, c.originalEvent = o, e.dispatchEvent(c), u && (d = u.call(l, c, o)), d;
}
function oa(e) {
	e.draggable = !1;
}
function sa() {
	Ui = !1;
}
function ca(e, t, n) {
	var r = I(Qr(n.el, 0, n.options, !0)), i = di(n.el, n.options, H), a = 10;
	return t ? e.clientX < i.left - a || e.clientY < r.top && e.clientX < r.right : e.clientY < i.top - a || e.clientY < r.bottom && e.clientX < r.left;
}
function la(e, t, n) {
	var r = I($r(n.el, n.options.draggable)), i = di(n.el, n.options, H), a = 10;
	return t ? e.clientX > i.right + a || e.clientY > r.bottom && e.clientX > r.left : e.clientY > i.bottom + a || e.clientX > r.right && e.clientY > r.top;
}
function ua(e, t, n, r, i, a, o, s) {
	var c = r ? e.clientY : e.clientX, l = r ? n.height : n.width, u = r ? n.top : n.left, d = r ? n.bottom : n.right, f = !1;
	if (!o) {
		if (s && Vi < l * i) {
			if (!zi && (Ri === 1 ? c > u + l * a / 2 : c < d - l * a / 2) && (zi = !0), zi) f = !0;
			else if (Ri === 1 ? c < u + Vi : c > d - Vi) return -Ri;
		} else if (c > u + l * (1 - i) / 2 && c < d - l * (1 - i) / 2) return da(t);
	}
	return f ||= o, f && (c < u + l * a / 2 || c > d - l * a / 2) ? c > u + l / 2 ? 1 : -1 : 0;
}
function da(e) {
	return ei(B) < ei(e) ? 1 : -1;
}
function fa(e) {
	for (var t = e.tagName + e.className + e.src + e.href + e.textContent, n = t.length, r = 0; n--;) r += t.charCodeAt(n);
	return r.toString(36);
}
function pa(e) {
	Wi.length = 0;
	for (var t = e.getElementsByTagName("input"), n = t.length; n--;) {
		var r = t[n];
		r.checked && Wi.push(r);
	}
}
function ma(e) {
	return setTimeout(e, 0);
}
function ha(e) {
	return clearTimeout(e);
}
Gi && M(document, "touchmove", function(e) {
	(J.active || Di) && e.cancelable && e.preventDefault();
}), J.utils = {
	on: M,
	off: N,
	css: F,
	find: Yr,
	is: function(e, t) {
		return !!Kr(e, t, e, !1);
	},
	extend: ii,
	throttle: si,
	closest: Kr,
	toggleClass: P,
	clone: ui,
	index: ei,
	nextTick: ma,
	cancelNextTick: ha,
	detectDirection: Xi,
	getChild: Qr,
	expando: L
}, J.get = function(e) {
	return e[L];
}, J.mount = function() {
	var e = [...arguments];
	e[0].constructor === Array && (e = e[0]), e.forEach(function(e) {
		if (!e.prototype || !e.prototype.constructor) throw `Sortable: Mounted plugin must be a constructor function, not ${{}.toString.call(e)}`;
		e.utils && (J.utils = kr(kr({}, J.utils), e.utils)), _i.mount(e);
	});
}, J.create = function(e, t) {
	return new J(e, t);
}, J.version = Fr;
var Y = [], ga, _a, va = !1, ya, ba, xa, Sa;
function Ca() {
	function e() {
		for (var e in this.defaults = {
			scroll: !0,
			forceAutoScrollFallback: !1,
			scrollSensitivity: 30,
			scrollSpeed: 10,
			bubbleScroll: !0
		}, this) e.charAt(0) === "_" && typeof this[e] == "function" && (this[e] = this[e].bind(this));
	}
	return e.prototype = {
		dragStarted: function(e) {
			var t = e.originalEvent;
			this.sortable.nativeDraggable ? M(document, "dragover", this._handleAutoScroll) : this.options.supportPointer ? M(document, "pointermove", this._handleFallbackAutoScroll) : t.touches ? M(document, "touchmove", this._handleFallbackAutoScroll) : M(document, "mousemove", this._handleFallbackAutoScroll);
		},
		dragOverCompleted: function(e) {
			var t = e.originalEvent;
			!this.options.dragOverBubble && !t.rootEl && this._handleAutoScroll(t);
		},
		drop: function() {
			this.sortable.nativeDraggable ? N(document, "dragover", this._handleAutoScroll) : (N(document, "pointermove", this._handleFallbackAutoScroll), N(document, "touchmove", this._handleFallbackAutoScroll), N(document, "mousemove", this._handleFallbackAutoScroll)), Ta(), wa(), ci();
		},
		nulling: function() {
			xa = _a = ga = va = Sa = ya = ba = null, Y.length = 0;
		},
		_handleFallbackAutoScroll: function(e) {
			this._handleAutoScroll(e, !0);
		},
		_handleAutoScroll: function(e, t) {
			var n = this, r = (e.touches ? e.touches[0] : e).clientX, i = (e.touches ? e.touches[0] : e).clientY, a = document.elementFromPoint(r, i);
			if (xa = e, t || this.options.forceAutoScrollFallback || Rr || Lr || Br) {
				Ea(e, this.options, a, t);
				var o = ri(a, !0);
				va && (!Sa || r !== ya || i !== ba) && (Sa && Ta(), Sa = setInterval(function() {
					var a = ri(document.elementFromPoint(r, i), !0);
					a !== o && (o = a, wa()), Ea(e, n.options, a, t);
				}, 10), ya = r, ba = i);
			} else {
				if (!this.options.bubbleScroll || ri(a, !0) === Xr()) {
					wa();
					return;
				}
				Ea(e, this.options, ri(a, !1), !1);
			}
		}
	}, Dr(e, {
		pluginName: "scroll",
		initializeByDefault: !0
	});
}
function wa() {
	Y.forEach(function(e) {
		clearInterval(e.pid);
	}), Y = [];
}
function Ta() {
	clearInterval(Sa);
}
var Ea = si(function(e, t, n, r) {
	if (t.scroll) {
		var i = (e.touches ? e.touches[0] : e).clientX, a = (e.touches ? e.touches[0] : e).clientY, o = t.scrollSensitivity, s = t.scrollSpeed, c = Xr(), l = !1, u;
		_a !== n && (_a = n, wa(), ga = t.scroll, u = t.scrollFn, ga === !0 && (ga = ri(n, !0)));
		var d = 0, f = ga;
		do {
			var p = f, m = I(p), h = m.top, ee = m.bottom, g = m.left, te = m.right, _ = m.width, ne = m.height, re = void 0, ie = void 0, ae = p.scrollWidth, oe = p.scrollHeight, v = F(p), se = p.scrollLeft, ce = p.scrollTop;
			p === c ? (re = _ < ae && (v.overflowX === "auto" || v.overflowX === "scroll" || v.overflowX === "visible"), ie = ne < oe && (v.overflowY === "auto" || v.overflowY === "scroll" || v.overflowY === "visible")) : (re = _ < ae && (v.overflowX === "auto" || v.overflowX === "scroll"), ie = ne < oe && (v.overflowY === "auto" || v.overflowY === "scroll"));
			var le = re && (Math.abs(te - i) <= o && se + _ < ae) - (Math.abs(g - i) <= o && !!se), y = ie && (Math.abs(ee - a) <= o && ce + ne < oe) - (Math.abs(h - a) <= o && !!ce);
			if (!Y[d]) for (var ue = 0; ue <= d; ue++) Y[ue] || (Y[ue] = {});
			(Y[d].vx != le || Y[d].vy != y || Y[d].el !== p) && (Y[d].el = p, Y[d].vx = le, Y[d].vy = y, clearInterval(Y[d].pid), (le != 0 || y != 0) && (l = !0, Y[d].pid = setInterval(function() {
				r && this.layer === 0 && J.active._onTouchMove(xa);
				var t = Y[this.layer].vy ? Y[this.layer].vy * s : 0, n = Y[this.layer].vx ? Y[this.layer].vx * s : 0;
				(typeof u != "function" || u.call(J.dragged.parentNode[L], n, t, e, xa, Y[this.layer].el) === "continue") && li(Y[this.layer].el, n, t);
			}.bind({ layer: d }), 24))), d++;
		} while (t.bubbleScroll && f !== c && (f = ri(f, !1)));
		va = l;
	}
}, 30), Da = function(e) {
	var t = e.originalEvent, n = e.putSortable, r = e.dragEl, i = e.activeSortable, a = e.dispatchSortableEvent, o = e.hideGhostForTarget, s = e.unhideGhostForTarget;
	if (t) {
		var c = n || i;
		o();
		var l = t.changedTouches && t.changedTouches.length ? t.changedTouches[0] : t, u = document.elementFromPoint(l.clientX, l.clientY);
		s(), c && !c.el.contains(u) && (a("spill"), this.onSpill({
			dragEl: r,
			putSortable: n
		}));
	}
};
function Oa() {}
Oa.prototype = {
	startIndex: null,
	dragStart: function(e) {
		var t = e.oldDraggableIndex;
		this.startIndex = t;
	},
	onSpill: function(e) {
		var t = e.dragEl, n = e.putSortable;
		this.sortable.captureAnimationState(), n && n.captureAnimationState();
		var r = Qr(this.sortable.el, this.startIndex, this.options);
		r ? this.sortable.el.insertBefore(t, r) : this.sortable.el.appendChild(t), this.sortable.animateAll(), n && n.animateAll();
	},
	drop: Da
}, Dr(Oa, { pluginName: "revertOnSpill" });
function ka() {}
ka.prototype = {
	onSpill: function(e) {
		var t = e.dragEl, n = e.putSortable || this.sortable;
		n.captureAnimationState(), t.parentNode && t.parentNode.removeChild(t), n.animateAll();
	},
	drop: Da
}, Dr(ka, { pluginName: "removeOnSpill" }), J.mount(new Ca()), J.mount(ka, Oa);
// src/api/order.ts
function Aa(e) {
	return e.filter((e) => e.position !== null).map((e) => e.file.file_index);
}
function ja(e, t) {
	return e.length === t.length && e.every((e, n) => e === t[n]);
}
function Ma(e, t, n) {
	let r = e.filter((e) => e !== t);
	return n ? [...r, t] : r.length ? r : [...e];
}
function Na(e, t) {
	return {
		...e,
		file_order: [...t]
	};
}
function Pa(e, t) {
	let n = new Set(t.files.map((e) => e.file_index));
	return e.filter((e) => n.has(e));
}
function Fa(e, t, n) {
	let r = [], i = /* @__PURE__ */ new Set();
	for (let a of [...e.filter((e) => n.has(e)), ...t]) i.has(a) || (i.add(a), r.push(a));
	return r;
}
// src/components/sk-file-table.ts
var Ia = {
	strobe: "strobe",
	flickering: "strobe",
	pulse: "pulse",
	pulsing: "pulse"
}, X = class extends S {
	constructor(...e) {
		super(...e), this.rows = [], this.playing = null, this.remaining = null, this.highlight = null, this.busy = /* @__PURE__ */ new Set(), this.disabled = !1, this.narrow = !1, this.details = !1, this.ordering = !1, this._dragAnchor = null, this._dragging = !1, this._shownHighlight = null, this._onWindowClick = (e) => {
			let t = e.composedPath();
			for (let e of this.renderRoot.querySelectorAll("details[open]")) t.includes(e) || (e.open = !1);
		};
	}
	static {
		this.styles = [D, o`
			:host {
				display: block;
			}

			table {
				width: 100%;
				border-collapse: collapse;
			}

			th {
				text-align: left;
				font-weight: 500;
				color: var(--secondary-text-color);
				font-size: 12px;
				padding: 4px 8px;
				border-bottom: 1px solid var(--divider-color);
				white-space: nowrap;
			}

			td {
				padding: 4px 8px;
				border-bottom: 1px solid var(--divider-color);
				vertical-align: middle;
			}

			tr.off td,
			li.off .main {
				color: var(--secondary-text-color);
			}

			tr.playing td,
			li.playing {
				background: rgba(var(--rgb-primary-color, 3, 169, 244), 0.12);
			}

			tr.new td,
			li.new {
				background: rgba(var(--rgb-primary-color, 3, 169, 244), 0.25);
			}

			@media (prefers-reduced-motion: no-preference) {
				tr.new td,
				li.new {
					animation: new-row 5s ease-out forwards;
				}
			}

			@keyframes new-row {
				from {
					background: rgba(var(--rgb-primary-color, 3, 169, 244), 0.35);
				}
				to {
					background: transparent;
				}
			}

			.position {
				width: 2em;
				text-align: right;
				font-variant-numeric: tabular-nums;
			}

			.name {
				word-break: break-word;
			}

			.num {
				font-variant-numeric: tabular-nums;
			}

			.actions {
				white-space: nowrap;
				text-align: right;
			}

			.icons {
				display: inline-flex;
				gap: 4px;
				align-items: center;
				vertical-align: middle;
			}

			.icons img {
				width: 28px;
				height: 28px;
				object-fit: contain;
			}

			.glyph {
				display: inline-block;
				width: 28px;
				height: 28px;
				background-color: var(--primary-text-color);
				-webkit-mask: var(--sk-icon) center / contain no-repeat;
				mask: var(--sk-icon) center / contain no-repeat;
			}

			tr.off .glyph,
			li.off .glyph {
				background-color: var(--secondary-text-color);
			}

			.swatch {
				display: inline-block;
				box-sizing: border-box;
				width: 20px;
				height: 20px;
				border-radius: 50%;
				border: 1px solid var(--divider-color);
				vertical-align: middle;
			}

			.swatch.dark {
				background: transparent !important;
				border-style: dashed;
			}

			.swatch.cycle {
				background: conic-gradient(red, yellow, lime, cyan, blue, magenta, red) !important;
			}

			/* A preset light scene: its two colors, half and half when still */
			.swatch.scene {
				background: linear-gradient(135deg, var(--sk-c1) 50%, var(--sk-c2) 50%);
			}

			@media (prefers-reduced-motion: no-preference) {
				.swatch.strobe {
					animation: strobe 0.6s steps(1, end) infinite;
				}

				.swatch.pulse {
					animation: pulse 2s ease-in-out infinite;
				}

				/* Scenes move between their colors as the device does: Static
				   switches, Pulse fades, Strobe flashes each color in turn */
				.swatch.scene.scene-switch,
				.swatch.scene.scene-fade,
				.swatch.scene.scene-strobe {
					background: var(--sk-c1);
					animation-duration: var(--sk-duration, 2s);
					animation-iteration-count: infinite;
				}

				.swatch.scene.scene-switch {
					animation-name: scene-switch;
					animation-timing-function: steps(1, end);
				}

				.swatch.scene.scene-fade {
					animation-name: scene-fade;
					animation-timing-function: ease-in-out;
				}

				.swatch.scene.scene-strobe {
					animation-name: scene-strobe;
					animation-timing-function: steps(1, end);
				}
			}

			@keyframes scene-switch {
				50% {
					background: var(--sk-c2);
				}
			}

			@keyframes scene-fade {
				0%,
				100% {
					background: var(--sk-c1);
				}
				50% {
					background: var(--sk-c2);
				}
			}

			@keyframes scene-strobe {
				25% {
					background: transparent;
				}
				50% {
					background: var(--sk-c2);
				}
				75% {
					background: transparent;
				}
			}

			@keyframes strobe {
				50% {
					opacity: 0.1;
				}
			}

			@keyframes pulse {
				50% {
					opacity: 0.25;
				}
			}

			button,
			summary.button {
				display: inline-flex;
				align-items: center;
				justify-content: center;
				gap: 4px;
				font: inherit;
				font-size: 14px;
				color: var(--primary-text-color);
				background: transparent;
				border: none;
				border-radius: 50%;
				width: 40px;
				height: 40px;
				padding: 0;
				cursor: pointer;
			}

			summary.button {
				box-sizing: border-box;
			}

			button:hover:not(:disabled),
			summary.button:hover {
				background: var(--secondary-background-color);
			}

			button:disabled {
				color: var(--disabled-text-color, #999);
				cursor: default;
			}

			button.play {
				color: var(--primary-color);
			}

			.remaining {
				margin-right: 4px;
				font-size: 13px;
				color: var(--primary-color);
				vertical-align: middle;
			}

			ul {
				list-style: none;
				margin: 0;
				padding: 0;
			}

			li {
				display: flex;
				align-items: center;
				gap: 8px;
				padding: 8px 0;
				border-bottom: 1px solid var(--divider-color);
			}

			li .main {
				flex: 1;
				min-width: 0;
			}

			li .line2 {
				display: flex;
				flex-wrap: wrap;
				gap: 8px;
				align-items: center;
				margin-top: 4px;
				font-size: 12px;
			}

			details {
				position: relative;
			}

			summary {
				list-style: none;
			}

			summary::-webkit-details-marker {
				display: none;
			}

			.menu {
				position: absolute;
				right: 0;
				z-index: 1;
				min-width: 140px;
				padding: 4px 0;
				background: var(--card-background-color, #fff);
				border-radius: 4px;
				box-shadow: var(--ha-card-box-shadow, 0 2px 8px rgba(0, 0, 0, 0.3));
			}

			.menu button {
				width: 100%;
				height: 40px;
				border-radius: 0;
				justify-content: flex-start;
				padding: 0 16px;
			}

			.empty {
				padding: 16px 0;
			}

			.visually-hidden {
				position: absolute;
				width: 1px;
				height: 1px;
				overflow: hidden;
				clip-path: inset(50%);
				white-space: nowrap;
			}

			.handle-cell,
			.enabled-cell {
				width: 24px;
				padding-right: 0;
			}

			.handle,
			.grip {
				display: inline-flex;
				align-items: center;
				justify-content: center;
				width: 32px;
				height: 40px;
				color: var(--secondary-text-color);
				cursor: grab;
				/* A drag on the handle moves the row, not the page */
				touch-action: none;
			}

			.handle.locked,
			.grip.locked {
				color: var(--disabled-text-color, #999);
				cursor: default;
			}

			.handle.none {
				visibility: hidden;
			}

			input.enabled {
				width: 18px;
				height: 18px;
				margin: 0;
				cursor: pointer;
				accent-color: var(--primary-color);
			}

			input.enabled:disabled {
				cursor: default;
			}

			.sortable-ghost td,
			li.sortable-ghost {
				background: rgba(var(--rgb-primary-color, 3, 169, 244), 0.2);
			}

			.sortable-fallback {
				opacity: 0.8;
				background: var(--card-background-color, #fff);
				box-shadow: var(--ha-card-box-shadow, 0 2px 8px rgba(0, 0, 0, 0.3));
			}
		`];
	}
	render() {
		return this.profile ? this.rows.length ? this.narrow ? this._renderList() : this._renderTable() : b`<p class="empty secondary">${E.noFiles}</p>` : x;
	}
	_renderTable() {
		let e = this.profile, t = e.eye_icons.length > 0;
		return b`
			<table>
				<thead>
					<tr>
						<th class="handle-cell"></th>
						<th class="enabled-cell" title=${E.columnEnabledTitle}>
							<span class="visually-hidden">${E.columnEnabledTitle}</span>
						</th>
						<th class="position">${E.columnPosition}</th>
						<th>${E.columnName}</th>
						${e.lights.map((e) => b`<th>${e.label}</th>`)}
						<th>${E.columnMovement}</th>
						${t ? b`<th>${E.columnEye}</th>` : x}
						${this.details ? b`<th>${E.columnIndex}</th>
										<th>${E.columnCluster}</th>` : x}
						<th class="actions"><span class="secondary">${E.columnActions}</span></th>
					</tr>
				</thead>
				<tbody>
					${Tr(this.rows, (e) => e.file.file_index, ({ file: n, position: r }) => b`
							<tr
								class=${this._rowClass(n, r)}
								data-file-index=${n.file_index}
							>
								<td class="handle-cell">${this._renderHandle(n, r)}</td>
								<td class="enabled-cell">${this._renderEnabled(n, r)}</td>
								<td class="position">${this._renderPosition(r)}</td>
								<td class="name">${n.name}</td>
								${e.lights.map((e) => b`<td>
											${this._renderSwatch(e.label, n.lights.find((t) => t.channel === e.channel), n.light_scene)}
										</td>`)}
								<td>${this._renderMovements(n)}</td>
								${t ? b`<td>${this._renderEye(n)}</td>` : x}
								${this.details ? b`<td class="num">${n.file_index}</td>
												<td class="num">${n.cluster}</td>` : x}
								<td class="actions">
									${this._renderPlayButton(n)}
									<button
										class="edit"
										title=${this._title(E.edit)}
										aria-label=${E.edit}
										?disabled=${this._isDisabled(n)}
										@click=${() => this._fire("sk-edit", n)}
									>
										<ha-icon icon="mdi:pencil"></ha-icon>
									</button>
									<button
										class="delete"
										title=${this._title(E.delete)}
										aria-label=${E.delete}
										?disabled=${this._isDisabled(n)}
										@click=${() => this._fire("sk-delete", n)}
									>
										<ha-icon icon="mdi:delete"></ha-icon>
									</button>
								</td>
							</tr>
						`)}
				</tbody>
			</table>
		`;
	}
	_renderList() {
		let e = this.profile, t = e.eye_icons.length > 0;
		return b`
			<ul>
				${Tr(this.rows, (e) => e.file.file_index, ({ file: n, position: r }) => b`
						<li
							class=${this._rowClass(n, r)}
							data-file-index=${n.file_index}
						>
							${this._renderHandle(n, r)}
							${this._renderEnabled(n, r)}
							<div class="main">
								<div>
									<span class="num">${this._renderPosition(r)}</span>
									<span class="name">${n.name}</span>
								</div>
								<div class="line2">
									<span class="icons">
										${e.lights.map((e) => this._renderSwatch(e.label, n.lights.find((t) => t.channel === e.channel), n.light_scene))}
									</span>
									${this._renderMovements(n)}
									${t ? this._renderEye(n) : x}
									${this.details ? b`<span class="secondary num"
													>${E.columnIndex} ${n.file_index} ·
													${E.columnCluster} ${n.cluster}</span
												>` : x}
								</div>
							</div>
							${this._renderPlayButton(n)}
							<details
								@toggle=${this._onMenuToggle}
								@keydown=${this._onMenuKeydown}
							>
								<summary
									class="button"
									title=${E.moreActions}
									aria-label=${E.moreActions}
								>
									<ha-icon icon="mdi:dots-vertical"></ha-icon>
								</summary>
								<div class="menu">
									<button
										class="edit"
										title=${this._title(E.edit)}
										?disabled=${this._isDisabled(n)}
										@click=${(e) => {
			this._closeMenu(e), this._fire("sk-edit", n);
		}}
									>
										<ha-icon icon="mdi:pencil"></ha-icon>
										${E.edit}
									</button>
									<button
										class="delete"
										title=${this._title(E.delete)}
										?disabled=${this._isDisabled(n)}
										@click=${(e) => {
			this._closeMenu(e), this._fire("sk-delete", n);
		}}
									>
										<ha-icon icon="mdi:delete"></ha-icon>
										${E.delete}
									</button>
								</div>
							</details>
						</li>
					`)}
			</ul>
		`;
	}
	_rowClass(e, t) {
		return [
			t === null ? "off" : "on",
			e.file_index === this.playing ? "playing" : "",
			e.file_index === this.highlight ? "new" : ""
		].filter(Boolean).join(" ");
	}
	_renderHandle(e, t) {
		return t === null ? b`<span class="handle none" aria-hidden="true"></span>` : e.name.trim() ? b`<span
			class="handle ${this._dragLocked ? "locked" : ""}"
			title=${this._title(E.dragTitle)}
			aria-hidden="true"
			data-file-index=${e.file_index}
		>
			<ha-icon icon="mdi:drag"></ha-icon>
		</span>` : b`<span
				class="grip locked"
				title=${E.namelessInOrder}
				aria-hidden="true"
			>
				<ha-icon icon="mdi:drag"></ha-icon>
			</span>`;
	}
	_renderEnabled(e, t) {
		let n = t !== null, r = e.name.trim() !== "", i = n && this._writable(this._order.filter((t) => t !== e.file_index)).length === 0, a = !n && !r;
		return b`<input
			type="checkbox"
			class="enabled"
			title=${i ? E.lastEnabled : a ? E.namelessFile : n && !r && !this._orderLocked ? E.namelessInOrder : this._title(n ? E.disableTitle : E.enableTitle)}
			aria-label=${E.enabledLabel(e.name)}
			.checked=${k(n)}
			?disabled=${this._orderLocked || i || a}
			@change=${(t) => this._onEnabledChange(t, e, t.target.checked)}
		/>`;
	}
	get _enabledCount() {
		return this.rows.filter((e) => e.position !== null).length;
	}
	get _order() {
		return Aa(this.rows);
	}
	_writable(e) {
		let t = new Set(this.rows.filter((e) => !e.file.name.trim()).map((e) => e.file.file_index));
		return e.filter((e) => !t.has(e));
	}
	get _dragLocked() {
		return this._orderLocked || this._enabledCount < 2;
	}
	get _orderLocked() {
		return this.disabled || this.disabledReason !== void 0 || this.ordering;
	}
	_title(e) {
		return this.disabled ? e : this.disabledReason === void 0 ? this.ordering ? E.orderSaving : e : this.disabledReason;
	}
	_onEnabledChange(e, t, n) {
		let r = this._order, i = Ma(r, t.file_index, n);
		i.length !== r.length && this._fireOrder(i), e.target.checked = !n, this.requestUpdate();
	}
	_fireOrder(e) {
		let t = this._writable(e);
		t.length && this.dispatchEvent(new CustomEvent("sk-order", {
			detail: { order: t },
			bubbles: !0,
			composed: !0
		}));
	}
	updated(e) {
		if (e.has("highlight") && (this._shownHighlight = null), this.highlight !== null && this._shownHighlight !== this.highlight) {
			let e = this.renderRoot.querySelector(`.new[data-file-index="${this.highlight}"]`);
			e && (this._shownHighlight = this.highlight, e.scrollIntoView?.({
				block: "nearest",
				behavior: "smooth"
			}));
		}
		let t = this.renderRoot.querySelector("tbody") ?? this.renderRoot.querySelector("ul");
		this._sortable && this._sortable.el !== t && this._destroySortable(), t && !this._sortable && (this._sortable = J.create(t, {
			handle: ".handle",
			draggable: ".on",
			forceFallback: !0,
			fallbackTolerance: 3,
			animation: 150,
			onChoose: (e) => this._keepCellWidths(e.item, !0),
			onUnchoose: (e) => this._keepCellWidths(e.item, !1),
			onStart: (e) => this._onDragStart(e),
			onEnd: (e) => this._onDragEnd(e)
		})), this._dragging || this._sortable?.option("disabled", this._dragLocked);
	}
	_keepCellWidths(e, t) {
		for (let n of e.querySelectorAll(":scope > td")) n.style.width = t ? `${n.getBoundingClientRect().width}px` : "", n.style.boxSizing = t ? "border-box" : "";
	}
	_onDragStart(e) {
		this._dragAnchor = e.item.nextSibling, this._dragging = !0, this._fireDrag(!0);
	}
	_fireDrag(e) {
		this.dispatchEvent(new CustomEvent("sk-order-drag", {
			detail: { dragging: e },
			bubbles: !0,
			composed: !0
		}));
	}
	_onDragEnd(e) {
		let { item: t, from: n } = e, r = this._droppedOrder(n, t), i = this._dragAnchor;
		if (this._dragAnchor = null, this._dragging = !1, !i) n.appendChild(t);
		else if (i.parentNode !== n) {
			t.remove(), this._fireDrag(!1), this.requestUpdate();
			return;
		} else n.insertBefore(t, i);
		r && !ja(r, this._order) && this._fireOrder(r), this._fireDrag(!1), this.requestUpdate();
	}
	_droppedOrder(e, t) {
		let n = this._order, r = Number(t.dataset.fileIndex);
		if (!n.includes(r)) return;
		let i = new Set(n), a = /* @__PURE__ */ new Set(), o = [];
		for (let t of e.children) {
			let e = Number(t.dataset.fileIndex);
			t.classList.contains("sortable-fallback") || !i.has(e) || a.has(e) || (a.add(e), o.push(e));
		}
		return o.length === n.length ? o : void 0;
	}
	_renderPosition(e) {
		return e === null ? b`<span title=${E.notInOrder}>–</span>` : b`<span title=${E.positionTitle(e)}>${e}</span>`;
	}
	_renderSwatch(e, t, n = null) {
		if (!t) return x;
		if (t.brightness > 0 && n !== null && fr[n]) return this._renderSceneSwatch(e, t, n);
		if (t.brightness === 0) return b`<span
				class="swatch dark"
				role="img"
				title=${E.lightOff(e)}
				aria-label=${E.lightOff(e)}
			></span>`;
		let r = this.profile?.light_modes[t.effect_mode - 1] ?? String(t.effect_mode), i = E.lightTitle(e, r, t.rgb, t.brightness, t.color_cycle), a = [
			"swatch",
			t.color_cycle ? "cycle" : "",
			Ia[r.toLowerCase()] ?? ""
		].filter(Boolean).join(" "), o = .35 + .65 * Math.min(t.brightness, 255) / 255, [s, c, l] = t.rgb;
		return b`<span
			class=${a}
			role="img"
			title=${i}
			aria-label=${i}
			style="background-color: rgb(${s}, ${c}, ${l}); opacity: ${o}"
		></span>`;
	}
	_renderSceneSwatch(e, t, n) {
		let r = this.profile?.light_modes[t.effect_mode - 1] ?? String(t.effect_mode), i = Ia[r.toLowerCase()], a = E.lightSceneTitle(e, E.editSceneNames[n] ?? String(n), r, t.brightness), o = this.profile?.max_effect_speed || 254, s = 1 - Math.min(Math.max(t.effect_speed, 0), o) / o, c = i ? .6 + 3.4 * s : 2, l = i === "pulse" ? "scene-fade" : i === "strobe" ? "scene-strobe" : "scene-switch", u = .35 + .65 * Math.min(t.brightness, 255) / 255, [d, f] = fr[n];
		return b`<span
			class="swatch scene ${l}"
			data-scene=${n}
			role="img"
			title=${a}
			aria-label=${a}
			style="--sk-c1: ${d}; --sk-c2: ${f}; --sk-duration: ${c.toFixed(2)}s; opacity: ${u}"
		></span>`;
	}
	_renderMovements(e) {
		let t = (this.profile?.movements ?? []).filter((t) => e.movements.includes(t.part));
		return t.length ? b`<span class="icons">
			${t.map((e) => b`<span
						class="glyph"
						role="img"
						aria-label=${e.label}
						title=${e.label}
						data-src=${e.icon_url}
						style="--sk-icon: url('${e.icon_url}')"
					></span>`)}
		</span>` : b`<span class="secondary">${E.noMovement}</span>`;
	}
	_renderEye(e) {
		if (e.eye_icon === null) return x;
		let t = this.profile?.eye_icons.find((t) => t.value === e.eye_icon);
		return t ? b`<span class="icons">
			<img src=${t.url} alt=${t.label} title=${t.label} loading="lazy" />
		</span>` : b`<span class="num">${e.eye_icon}</span>`;
	}
	_renderPlayButton(e) {
		let t = e.file_index === this.playing, n = t ? E.stop : E.play, r = t && this.remaining !== null ? E.remaining(this.remaining) : void 0;
		return b`${r === void 0 ? x : b`<span class="remaining num" aria-hidden="true">${r}</span>`}<button
			class=${t ? "stop" : "play"}
			title=${t ? r === void 0 ? n : E.stopRemaining(r) : this._title(n)}
			aria-label=${n}
			?disabled=${t ? this.disabled || this.busy.has(e.file_index) : this._isDisabled(e)}
			@click=${() => this._fire(t ? "sk-stop" : "sk-play", e)}
		>
			<ha-icon icon=${t ? "mdi:stop" : "mdi:play"}></ha-icon>
		</button>`;
	}
	_isDisabled(e) {
		return this._orderLocked || this.busy.has(e.file_index);
	}
	_fire(e, t) {
		this.dispatchEvent(new CustomEvent(e, {
			detail: { file: t },
			bubbles: !0,
			composed: !0
		}));
	}
	_closeMenu(e) {
		let t = e.currentTarget.closest("details");
		t && (t.open = !1);
	}
	_onMenuToggle(e) {
		let t = e.currentTarget;
		if (t.open) {
			for (let e of this.renderRoot.querySelectorAll("details[open]")) e !== t && (e.open = !1);
			this._focusMenu(t);
		}
	}
	_onMenuKeydown(e) {
		let t = e.currentTarget;
		e.key === "Escape" && t.open && (e.stopPropagation(), t.open = !1, t.querySelector("summary")?.focus());
	}
	_focusMenu(e) {
		e.querySelector(".menu button")?.focus();
	}
	connectedCallback() {
		super.connectedCallback(), window.addEventListener("click", this._onWindowClick, !0);
	}
	disconnectedCallback() {
		super.disconnectedCallback(), window.removeEventListener("click", this._onWindowClick, !0), this._destroySortable();
	}
	_destroySortable() {
		this._sortable?.destroy(), this._sortable = void 0, this._dragAnchor = null, this._dragging && (this._dragging = !1, this._fireDrag(!1));
	}
};
O([C({ attribute: !1 })], X.prototype, "profile", void 0), O([C({ attribute: !1 })], X.prototype, "rows", void 0), O([C({ attribute: !1 })], X.prototype, "playing", void 0), O([C({ attribute: !1 })], X.prototype, "remaining", void 0), O([C({ attribute: !1 })], X.prototype, "highlight", void 0), O([C({ attribute: !1 })], X.prototype, "busy", void 0), O([C({ type: Boolean })], X.prototype, "disabled", void 0), O([C({ attribute: !1 })], X.prototype, "disabledReason", void 0), O([C({
	type: Boolean,
	reflect: !0
})], X.prototype, "narrow", void 0), O([C({ type: Boolean })], X.prototype, "details", void 0), O([C({ type: Boolean })], X.prototype, "ordering", void 0);
// src/api/live.ts
function Z(e, t) {
	return t ? e?.states?.[t] : void 0;
}
var La = (e) => e !== void 0 && e.state !== "unavailable";
function Ra(e) {
	let t = /^(\d+)\s/.exec(e?.state ?? "");
	return t ? Number(t[1]) : null;
}
function za(e, t) {
	let n = e?.attributes.options;
	return (Array.isArray(n) ? n.find((e) => typeof e == "string" && Ra({ state: e }) === t.value) : void 0) ?? t.label;
}
function Ba(e) {
	if (e?.state !== "on") return 0;
	let t = Number(e.attributes.brightness);
	return Number.isFinite(t) ? t : 0;
}
function Va(e) {
	let t = e?.attributes.rgb_color;
	return Array.isArray(t) && t.length === 3 && t.every((e) => typeof e == "number") ? t : void 0;
}
function Ha(e, t) {
	return e.light_modes.indexOf(t?.state ?? "") + 1;
}
function Ua(e) {
	let t = Number.parseFloat(e?.state ?? "");
	return Number.isFinite(t) ? t : void 0;
}
var Wa = (e) => e?.state === "on";
function Ga(e, t) {
	return t.brightness === 0 ? {
		domain: "light",
		service: "turn_off",
		data: { entity_id: e }
	} : {
		domain: "light",
		service: "turn_on",
		data: {
			entity_id: e,
			...t.brightness === void 0 ? {} : { brightness: t.brightness },
			...t.rgb ? { rgb_color: t.rgb } : {}
		}
	};
}
var Ka = (e, t) => ({
	domain: "switch",
	service: t ? "turn_on" : "turn_off",
	data: { entity_id: e }
}), qa = (e, t) => ({
	domain: "select",
	service: "select_option",
	data: {
		entity_id: e,
		option: t
	}
}), Ja = (e, t) => ({
	domain: "number",
	service: "set_value",
	data: {
		entity_id: e,
		value: t
	}
}), Ya = (e) => ({
	domain: "button",
	service: "press",
	data: { entity_id: e }
});
async function Xa(e, t) {
	await e.callService(t.domain, t.service, t.data, void 0, !1);
}
// src/components/sk-live-controls.ts
var Za = 4e3, Qa = [
	255,
	255,
	255
], $a = class extends S {
	constructor(...e) {
		super(...e), this.open = !1, this.narrow = !1, this._pending = /* @__PURE__ */ new Map(), this._lastRgb = /* @__PURE__ */ new Map();
	}
	disconnectedCallback() {
		super.disconnectedCallback();
		for (let e of this._pending.values()) clearTimeout(e.timer);
		this._pending.clear();
	}
	willUpdate(e) {
		if (e.has("hass")) {
			for (let [e, t] of this._pending) {
				let n = e.slice(0, e.indexOf("|"));
				Z(this.hass, n) !== t.before && (clearTimeout(t.timer), this._pending.delete(e));
			}
			for (let e of this.controls?.lights ?? []) {
				let t = Va(Z(this.hass, e.light_entity));
				t && e.light_entity && this._lastRgb.set(e.light_entity, t);
			}
		}
	}
	static {
		this.styles = [D, o`
			:host {
				display: block;
			}

			button.head {
				display: flex;
				align-items: center;
				gap: 6px;
				width: 100%;
				padding: 4px 0;
				font: inherit;
				font-weight: 500;
				color: var(--primary-text-color);
				background: transparent;
				border: none;
				cursor: pointer;
				text-align: left;
			}

			button.head ha-icon {
				--mdc-icon-size: 20px;
				color: var(--secondary-text-color);
			}

			.body {
				display: flex;
				flex-direction: column;
				gap: 12px;
				padding: 4px 0 8px;
			}

			.reason {
				margin: 0;
				font-size: 14px;
				color: var(--secondary-text-color);
			}

			h4 {
				margin: 0 0 6px;
				font-size: 13px;
				font-weight: 500;
				color: var(--secondary-text-color);
			}

			.choices {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 6px;
			}

			.choice {
				display: inline-flex;
				flex-direction: column;
				align-items: center;
				gap: 2px;
				min-width: 56px;
				padding: 4px;
				font: inherit;
				font-size: 12px;
				color: var(--primary-text-color);
				background: transparent;
				border: 2px solid var(--divider-color);
				border-radius: 8px;
				cursor: pointer;
			}

			.choice[aria-pressed="true"] {
				border-color: var(--primary-color);
				background: rgba(var(--rgb-primary-color, 3, 169, 244), 0.12);
			}

			.choice:disabled,
			button.move:disabled {
				cursor: default;
				opacity: 0.5;
			}

			.glyph {
				display: inline-block;
				width: 28px;
				height: 28px;
				background-color: var(--primary-text-color);
				-webkit-mask: var(--sk-icon) center / contain no-repeat;
				mask: var(--sk-icon) center / contain no-repeat;
			}

			.eyes .choice {
				min-width: 0;
				padding: 2px;
			}

			.eyes img {
				display: block;
				width: 36px;
				height: 36px;
				object-fit: contain;
			}

			:host([narrow]) .eyes img {
				width: 28px;
				height: 28px;
			}

			:host([narrow]) .choice:not(.eye) {
				min-width: 48px;
			}

			:host([narrow]) .glyph {
				width: 22px;
				height: 22px;
			}

			button.move {
				display: inline-flex;
				align-items: center;
				gap: 4px;
				align-self: stretch;
				font: inherit;
				font-size: 14px;
				color: var(--primary-color);
				background: transparent;
				border: 1px solid var(--divider-color);
				border-radius: 8px;
				padding: 4px 12px 4px 8px;
				cursor: pointer;
			}

			.lights {
				display: grid;
				grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
				gap: 8px;
			}

			fieldset {
				margin: 0;
				padding: 4px 10px 8px;
				border: 1px solid var(--divider-color);
				border-radius: 8px;
				min-width: 0;
			}

			legend {
				padding: 0 4px;
				font-size: 13px;
				font-weight: 500;
			}

			.row {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 6px 10px;
				margin-top: 6px;
			}

			.row label {
				display: inline-flex;
				align-items: center;
				gap: 6px;
				font-size: 13px;
				color: var(--secondary-text-color);
			}

			.row label.slider {
				flex: 1 1 140px;
			}

			input[type="range"] {
				flex: 1;
				min-width: 80px;
				accent-color: var(--primary-color);
			}

			input[type="checkbox"] {
				margin: 0;
				accent-color: var(--primary-color);
			}

			input[type="color"] {
				width: 40px;
				height: 28px;
				padding: 0;
				border: 1px solid var(--divider-color);
				border-radius: 4px;
				background: transparent;
			}

			select {
				font: inherit;
				font-size: 13px;
				padding: 2px 6px;
				color: var(--primary-text-color);
				background: var(--card-background-color, #fff);
				border: 1px solid var(--divider-color);
				border-radius: 4px;
			}

			.num {
				min-width: 2.5em;
				text-align: right;
				font-variant-numeric: tabular-nums;
				color: var(--primary-text-color);
			}
		`];
	}
	render() {
		return b`
			<button
				class="head"
				aria-expanded=${this.open ? "true" : "false"}
				aria-controls=${this.open ? "body" : x}
				@click=${this._toggleOpen}
			>
				<ha-icon icon=${this.open ? "mdi:chevron-down" : "mdi:chevron-right"}></ha-icon>
				${E.liveControls}
			</button>
			${this.open ? this._renderBody() : x}
		`;
	}
	_toggleOpen() {
		this.dispatchEvent(new CustomEvent("sk-live-open", {
			detail: { open: !this.open },
			bubbles: !0,
			composed: !0
		}));
	}
	_renderBody() {
		let e = this.profile, t = this.controls;
		if (!e || !t) return x;
		let n = this.disabledReason !== void 0, r = [
			this._renderEyes(e, t, n),
			this._renderMovements(e, t, n),
			this._renderLights(e, t, n),
			this._renderVolume(t, n)
		].filter((e) => e !== x);
		return b`<div class="body" id="body">
			${this.disabledReason ? b`<p class="reason" role="status">${this.disabledReason}</p>` : x}
			${r.length ? r : b`<p class="reason">${E.liveNone}</p>`}
		</div>`;
	}
	_renderEyes(e, t, n) {
		let r = t.eye_icon_entity, i = Z(this.hass, r);
		if (!r || !i || !e.eye_icons.length) return x;
		let a = n || !La(i), o = this._shown(r, "eye", Ra(i));
		return b`<div class="eyes-part">
			<h4 id="live-eye">${E.editEye}</h4>
			<div class="choices eyes" role="group" aria-labelledby="live-eye">
				${e.eye_icons.map((e) => b`<button
						class="choice eye"
						data-value=${e.value}
						aria-pressed=${o === e.value ? "true" : "false"}
						aria-label=${e.label}
						title=${e.label}
						?disabled=${a}
						@click=${() => this._send(r, "eye", e.value, qa(r, za(i, e)))}
					>
						<img src=${e.url} alt="" loading="lazy" />
					</button>`)}
			</div>
		</div>`;
	}
	_renderMovements(e, t, n) {
		let r = e.movements.flatMap((e) => {
			let n = t.movements.find((t) => t.part === e.part)?.entity ?? null, r = Z(this.hass, n);
			return n && r ? [{
				movement: e,
				entityId: n,
				entity: r
			}] : [];
		});
		if (!r.length) return x;
		let i = t.trigger_movement_entity, a = Z(this.hass, i), o = r.some(({ entityId: e, entity: t }) => this._shown(e, "on", Wa(t)));
		return b`<div class="movement-part">
			<h4 id="live-movement">${E.columnMovement}</h4>
			<div class="choices" role="group" aria-labelledby="live-movement">
				${r.map(({ movement: e, entityId: t, entity: r }) => {
			let i = this._shown(t, "on", Wa(r));
			return b`<button
						class="choice movement"
						data-part=${e.part}
						aria-pressed=${i ? "true" : "false"}
						title=${e.label}
						?disabled=${n || !La(r)}
						@click=${() => this._send(t, "on", !i, Ka(t, !i))}
					>
						<span class="glyph" style="--sk-icon: url('${e.icon_url}')"></span>
						${e.label}
					</button>`;
		})}
				${i && a ? b`<button
								class="move"
								title=${o ? E.liveMoveTitle : E.liveMoveNone}
								?disabled=${n || !La(a) || !o}
								@click=${() => this._call(Ya(i))}
							>
								<ha-icon icon="mdi:run"></ha-icon>
								${E.liveMove}
							</button>` : x}
			</div>
		</div>`;
	}
	_renderLights(e, t, n) {
		let r = e.lights.flatMap((r) => {
			let i = t.lights.find((e) => e.channel === r.channel);
			return i && (Z(this.hass, i.light_entity) || Z(this.hass, i.effect_mode_entity) || Z(this.hass, i.color_cycle_entity)) ? [this._renderLight(e, r.label, i, n)] : [];
		});
		return r.length ? b`<div class="lights-part">
					<h4>${E.liveLights}</h4>
					<div class="lights">${r}</div>
				</div>` : x;
	}
	_renderLight(e, t, n, r) {
		let i = `live-light-${n.channel}`, a = n.light_entity, o = Z(this.hass, a), s = n.effect_mode_entity, c = Z(this.hass, s), l = n.effect_speed_entity, u = Z(this.hass, l), d = n.color_cycle_entity, f = Z(this.hass, d), p = s ? this._shown(s, "mode", Ha(e, c)) : 0, m = (e) => e.target.valueAsNumber;
		return b`<fieldset class="light" data-channel=${n.channel}>
			<legend>${t}</legend>
			${a && o ? this._renderLightColor(i, a, o, r) : x}
			<div class="row">
				${s && c ? b`<label>
								${E.editEffect}
								<select
									class="mode"
									?disabled=${r || !La(c)}
									.value=${k(String(p))}
									@change=${(t) => {
			let n = Number(t.target.value), r = e.light_modes[n - 1];
			r && this._send(s, "mode", n, qa(s, r));
		}}
								>
									${p ? x : b`<option value="0" selected disabled hidden>–</option>`}
									${e.light_modes.map((e, t) => b`<option
											value=${t + 1}
											?selected=${p === t + 1}
										>
											${e}
										</option>`)}
								</select>
							</label>` : x}
				${d && f ? b`<label>
								<input
									type="checkbox"
									class="cycle"
									?disabled=${r || !La(f)}
									.checked=${k(this._shown(d, "on", Wa(f)))}
									@change=${(e) => {
			let t = e.target.checked;
			this._send(d, "on", t, Ka(d, t));
		}}
								/>
								${E.editColorCycle}
							</label>` : x}
			</div>
			${l && u && (!p || br(e, p)) ? b`<div class="row">
							<label class="slider">
								${E.editSpeed}
								<span class="secondary speed-end">${E.speedSlower}</span>
								<input
									type="range"
									class="speed"
									title=${E.speedTitle}
									min="0"
									max=${e.max_effect_speed}
									?disabled=${r || !La(u)}
									.value=${k(String(this._shown(l, "value", Ua(u) ?? 0)))}
									@change=${(e) => {
			let t = m(e);
			this._send(l, "value", t, Ja(l, t));
		}}
								/>
								<span class="secondary speed-end">${E.speedFaster}</span>
							</label>
						</div>` : x}
		</fieldset>`;
	}
	_renderLightColor(e, t, n, r) {
		let i = r || !La(n), a = this._shown(t, "brightness", Ba(n)), o = this._shown(t, "rgb", Va(n) ?? this._lastRgb.get(t) ?? Qa);
		return b`<div class="row">
			<label>
				<input
					type="checkbox"
					class="on"
					?disabled=${i}
					.checked=${k(a > 0)}
					@change=${(e) => {
			let n = e.target.checked;
			this._send(t, "brightness", n ? 255 : 0, Ga(t, n ? {} : { brightness: 0 }));
		}}
				/>
				${E.liveLightOn}
			</label>
			<input
				id="${e}-color"
				class="color"
				type="color"
				aria-label=${a > 0 ? E.editColor : E.liveColorOff}
				title=${a > 0 ? E.editColor : E.liveColorOff}
				?disabled=${i}
				.value=${k(xr(o))}
				@change=${(e) => {
			let n = Sr(e.target.value);
			n && this._send(t, "rgb", n, Ga(t, { rgb: n }));
		}}
			/>
			<label class="slider">
				<ha-icon icon="mdi:brightness-6" title=${E.editBrightness}></ha-icon>
				<input
					type="range"
					class="brightness"
					aria-label=${E.editBrightness}
					min="0"
					max="255"
					?disabled=${i}
					.value=${k(String(a))}
					@change=${(e) => {
			let n = e.target.valueAsNumber;
			this._send(t, "brightness", n, Ga(t, { brightness: n }));
		}}
				/>
			</label>
		</div>`;
	}
	_renderVolume(e, t) {
		let n = e.volume_entity, r = Z(this.hass, n);
		if (!n || !r) return x;
		let i = this._shown(n, "value", Ua(r)), a = Number(r.attributes.min ?? 0), o = Number(r.attributes.max ?? 100);
		return b`<div class="volume-part">
			<h4 id="live-volume">${E.liveVolume}</h4>
			<div class="row">
				<label class="slider">
					<input
						type="range"
						class="volume"
						aria-labelledby="live-volume"
						min=${a}
						max=${o}
						?disabled=${t || !La(r)}
						.value=${k(String(i ?? a))}
						@change=${(e) => {
			let t = e.target.valueAsNumber;
			this._send(n, "value", t, Ja(n, t));
		}}
					/>
					<span class="num">${i === void 0 ? "–" : `${Math.round(i)}%`}</span>
				</label>
			</div>
		</div>`;
	}
	_shown(e, t, n) {
		let r = this._pending.get(`${e}|${t}`);
		return r ? r.value : n;
	}
	_send(e, t, n, r) {
		let i = `${e}|${t}`, a = this._pending.get(i);
		a && clearTimeout(a.timer);
		let o = {
			value: n,
			before: Z(this.hass, e)
		};
		this._pending.set(i, o), this.requestUpdate();
		let s = () => {
			this._pending.get(i) === o && (clearTimeout(o.timer), this._pending.delete(i), this.requestUpdate());
		};
		this._call(r).then((e) => {
			e ? this._pending.get(i) === o && (o.timer = setTimeout(s, Za)) : s();
		});
	}
	async _call(e) {
		let t = this.hass;
		if (!t) return !1;
		try {
			return await Xa(t, e), !0;
		} catch (e) {
			let t = E.liveFailed(T(e));
			return this.onError ? this.onError(t) : Lt(this, t), !1;
		}
	}
};
O([C({ attribute: !1 })], $a.prototype, "hass", void 0), O([C({ attribute: !1 })], $a.prototype, "profile", void 0), O([C({ attribute: !1 })], $a.prototype, "controls", void 0), O([C({
	type: Boolean,
	reflect: !0
})], $a.prototype, "open", void 0), O([C({ attribute: !1 })], $a.prototype, "disabledReason", void 0), O([C({
	type: Boolean,
	reflect: !0
})], $a.prototype, "narrow", void 0), O([C({ attribute: !1 })], $a.prototype, "onError", void 0);
// src/components/sk-media-browser.ts
var eo = class extends S {
	constructor(...e) {
		super(...e), this._path = [], this._loading = !1, this._load = 0;
	}
	static {
		this.styles = [D, o`
			:host {
				display: block;
			}

			nav {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 2px;
				margin-bottom: 8px;
				font-size: 14px;
			}

			nav button {
				font: inherit;
				color: var(--primary-color);
				background: transparent;
				border: none;
				border-radius: 4px;
				padding: 4px 6px;
				cursor: pointer;
			}

			nav button:hover {
				background: var(--secondary-background-color);
			}

			nav .current {
				padding: 4px 6px;
				font-weight: 500;
			}

			ul {
				list-style: none;
				margin: 0;
				padding: 0;
				max-height: 320px;
				overflow: auto;
				border: 1px solid var(--divider-color);
				border-radius: 8px;
			}

			li + li {
				border-top: 1px solid var(--divider-color);
			}

			li button {
				display: flex;
				align-items: center;
				gap: 12px;
				width: 100%;
				min-height: 44px;
				padding: 6px 12px;
				font: inherit;
				font-size: 14px;
				text-align: left;
				color: var(--primary-text-color);
				background: transparent;
				border: none;
				cursor: pointer;
			}

			li button:hover {
				background: var(--secondary-background-color);
			}

			li button[aria-pressed="true"] {
				background: rgba(var(--rgb-primary-color, 3, 169, 244), 0.15);
				font-weight: 500;
			}

			li ha-icon {
				flex: none;
				color: var(--secondary-text-color);
			}

			.title {
				flex: 1;
				min-width: 0;
				word-break: break-word;
			}

			.message {
				padding: 12px;
			}

			.error {
				color: var(--error-color, #db4437);
			}
		`];
	}
	willUpdate(e) {
		e.has("hass") && this.hass && !this._folder && !this._loading && this._open(void 0, []);
	}
	render() {
		let e = this._folder;
		return b`
			<nav aria-label=${E.mediaHome}>
				${this._path.map((e, t) => b`<button
								class="crumb"
								@click=${() => this._open(e.id || void 0, this._path.slice(0, t))}
							>
								${e.title}</button
							><span aria-hidden="true">›</span>`)}
				<span class="current">${this._title(e)}</span>
			</nav>
			${this._renderList(e)}
		`;
	}
	_renderList(e) {
		let t = this._error ? b`<p class="message error" role="alert">
					${E.mediaFailed(this._error)}
				</p>` : x;
		if (this._loading || !e) return t === x ? b`<p class="message secondary">${E.mediaLoading}</p>` : t;
		let n = Dn(e);
		return n.length ? b`${t}<ul>
			${n.map((e) => b`<li>
					${e.can_expand ? b`<button
									class="folder"
									@click=${() => this._enter(e)}
								>
									<ha-icon icon="mdi:folder"></ha-icon>
									<span class="title">${e.title}</span>
									<ha-icon icon="mdi:chevron-right"></ha-icon>
								</button>` : b`<button
									class="item"
									aria-pressed=${e.media_content_id === this.selected ? "true" : "false"}
									@click=${() => this._pick(e)}
								>
									<ha-icon icon="mdi:music-note"></ha-icon>
									<span class="title">${e.title}</span>
								</button>`}
				</li>`)}
		</ul>` : b`${t}<p class="message secondary">${E.mediaEmpty}</p>`;
	}
	_title(e) {
		return this._path.length && e ? e.title : E.mediaHome;
	}
	_enter(e) {
		let t = this._folder;
		if (!t) return;
		let n = {
			id: this._path.length ? t.media_content_id : "",
			title: this._title(t)
		};
		this._open(e.media_content_id, [...this._path, n]);
	}
	async _open(e, t) {
		let n = this.hass;
		if (!n) return;
		let r = ++this._load;
		this._loading = !0, this._error = void 0;
		try {
			let i = await Tn(n, e);
			if (r !== this._load) return;
			this._folder = i, this._path = t;
		} catch (e) {
			r === this._load && (this._error = T(e));
		} finally {
			r === this._load && (this._loading = !1);
		}
	}
	_pick(e) {
		En(e) && this.dispatchEvent(new CustomEvent("sk-media-pick", {
			detail: { item: e },
			bubbles: !0,
			composed: !0
		}));
	}
};
O([C({ attribute: !1 })], eo.prototype, "hass", void 0), O([C({ attribute: !1 })], eo.prototype, "selected", void 0), O([w()], eo.prototype, "_folder", void 0), O([w()], eo.prototype, "_path", void 0), O([w()], eo.prototype, "_loading", void 0), O([w()], eo.prototype, "_error", void 0);
// src/components/sk-transfer-bar.ts
var to = class extends S {
	constructor(...e) {
		super(...e), this.cancelling = !1, this.disabled = !1;
	}
	static {
		this.styles = [D, o`
			:host {
				display: block;
			}

			.bar {
				display: flex;
				align-items: center;
				gap: 12px;
				padding: 8px 0;
			}

			.text {
				flex: 1;
				min-width: 0;
			}

			.label {
				display: flex;
				justify-content: space-between;
				gap: 8px;
				font-size: 14px;
				margin-bottom: 4px;
			}

			.name {
				overflow: hidden;
				text-overflow: ellipsis;
				white-space: nowrap;
			}

			.track {
				height: 6px;
				border-radius: 3px;
				background: var(--secondary-background-color, #e0e0e0);
				overflow: hidden;
			}

			.fill {
				height: 100%;
				background: var(--primary-color);
				transition: width 0.3s;
			}

			.note {
				font-size: 12px;
				margin-top: 4px;
			}

			.ended {
				margin: 8px 0;
				word-break: break-word;
			}

			.error {
				color: var(--error-color, #db4437);
			}

			button {
				font: inherit;
				font-size: 14px;
				color: var(--primary-color);
				background: transparent;
				border: 1px solid var(--divider-color);
				border-radius: 4px;
				padding: 6px 12px;
				cursor: pointer;
			}

			button:disabled {
				color: var(--disabled-text-color, #999);
				cursor: default;
			}
		`];
	}
	render() {
		let e = this.transfer;
		if (!e) return x;
		if (!e.in_progress) return e.status === "error" ? b`<p class="ended error" role="status">
					${E.transferFailed(e.filename, e.error)}
				</p>` : e.status === "cancelled" ? b`<p class="ended secondary" role="status">
					${E.transferCancelled(e.filename)}
				</p>` : x;
		let t = Math.max(0, Math.min(100, Math.round(e.progress)));
		return b`
			<div class="bar">
				<div class="text">
					<div class="label">
						<span class="name">${E.transferSending(e.filename)}</span>
						<span class="num">${t}%</span>
					</div>
					<div
						class="track"
						role="progressbar"
						aria-label=${E.transferSending(e.filename)}
						aria-valuemin="0"
						aria-valuemax="100"
						aria-valuenow=${t}
					>
						<div class="fill" style="width: ${t}%"></div>
					</div>
					<div class="note secondary">${E.transferBusy}</div>
				</div>
				<button
					?disabled=${this.cancelling || this.disabled}
					@click=${this._cancel}
				>
					${this.cancelling ? E.transferCancelling : E.transferCancel}
				</button>
			</div>
		`;
	}
	_cancel() {
		this.dispatchEvent(new CustomEvent("sk-cancel", {
			bubbles: !0,
			composed: !0
		}));
	}
};
O([C({ attribute: !1 })], to.prototype, "transfer", void 0), O([C({ type: Boolean })], to.prototype, "cancelling", void 0), O([C({ type: Boolean })], to.prototype, "disabled", void 0);
// src/api/transfer-settings.ts
var no = (e, t, n) => e.callService("switch", n ? "turn_on" : "turn_off", { entity_id: t });
async function ro(e, t, n, r) {
	let { switch_entity: i, value_entity: a } = t;
	if (!i || r !== null && !a) throw Error(`The ${n} entities aren't available`);
	r === null ? await no(e, i, !1) : (await no(e, i, !0), await e.callService("number", "set_value", {
		entity_id: a,
		value: r
	}));
}
var io = (e, t, n) => ro(e, t.chunk_size, "chunk size", n), ao = (e, t, n) => ro(e, t.chunk_delay, "chunk delay", n);
async function oo(e, t, n) {
	let { switch_entity: r, value_entity: i } = t.bitrate;
	if (!r || n !== null && !i) throw Error("The bitrate entities aren't available");
	n === null ? await no(e, r, !1) : (await no(e, r, !0), await e.callService("select", "select_option", {
		entity_id: i,
		option: n
	}));
}
// src/components/sk-transfer-settings.ts
var so = 10, co = 10, lo = 3e3;
function uo(e, t) {
	let n = (e, t) => e.override === t.override && (!e.override || e.value === t.value);
	return n(e.chunk_size, t.chunk_size) && n(e.chunk_delay, t.chunk_delay) && n(e.bitrate, t.bitrate);
}
function fo(e, { min: t, max: n, value: r }, i) {
	let a = Number(e.value);
	if (!Number.isFinite(a) || e.value.trim() === "") return e.value = String(r), null;
	let o = Math.min(n, Math.max(t, Math.round(a / i) * i));
	return e.value = String(o), o === r ? null : o;
}
var po = class extends S {
	constructor(...e) {
		super(...e), this.disabled = !1, this._busy = !1;
	}
	static {
		this.styles = [D, o`
			:host {
				display: block;
			}

			fieldset {
				margin: 16px 0 0;
				padding: 8px 12px 12px;
				border: 1px solid var(--divider-color);
				border-radius: 8px;
			}

			legend {
				padding: 0 4px;
				font-size: 14px;
				font-weight: 500;
				color: var(--secondary-text-color);
			}

			.row {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 8px 12px;
				min-height: 40px;
			}

			label {
				display: inline-flex;
				align-items: center;
				gap: 6px;
				font-size: 14px;
				cursor: pointer;
			}

			input[type="checkbox"] {
				width: 18px;
				height: 18px;
				margin: 0;
				accent-color: var(--primary-color);
			}

			input[type="number"],
			select {
				box-sizing: border-box;
				font: inherit;
				font-size: 14px;
				color: var(--primary-text-color);
				background: var(--card-background-color, #fff);
				border: 1px solid var(--divider-color);
				border-radius: 4px;
				padding: 6px 8px;
			}

			input[type="number"] {
				width: 6em;
			}

			.note {
				font-size: 12px;
				color: var(--secondary-text-color);
			}

			.warning {
				margin: 4px 0;
				font-size: 12px;
				color: var(--warning-color, #ffa600);
			}

			.error {
				margin: 4px 0;
				font-size: 12px;
				color: var(--error-color, #db4437);
			}
		`];
	}
	willUpdate(e) {
		e.has("settings") && this._expected && this.settings && uo(this.settings, this._expected) && this._dropExpected();
	}
	updated() {
		let e = this.renderRoot.querySelector("select.bitrate"), t = this._expected ?? this.settings;
		e && t && e.value !== t.bitrate.value && (e.value = t.bitrate.value);
	}
	render() {
		let e = this._expected ?? this.settings;
		if (!e) return x;
		let { chunk_size: t, chunk_delay: n, bitrate: r } = e, i = this.disabled || this._busy, a = !t.override && t.auto !== null && t.auto < 100;
		return b`
			<fieldset>
				<legend>${E.transferSettings}</legend>
				<div class="row">
					<label>
						<input
							type="checkbox"
							class="chunk-override"
							.checked=${k(t.override)}
							?disabled=${i || !t.switch_entity || !t.value_entity}
							@change=${this._onChunkOverride}
						/>
						${E.chunkOverride}
					</label>
					${t.override ? b`<span>
									<input
										type="number"
										class="chunk-size"
										aria-label=${E.chunkOverride}
										min=${t.min}
										max=${t.max}
										step=${so}
										.value=${k(String(t.value))}
										?disabled=${i}
										@change=${this._onChunkSize}
									/>
									${E.chunkUnit}
								</span>` : b`<span class="note">${E.chunkAuto(t.auto)}</span>`}
				</div>
				${a && t.auto !== null ? b`<p class="warning">${E.chunkSmall(t.auto)}</p>` : x}
				<div class="row">
					<label>
						<input
							type="checkbox"
							class="delay-override"
							.checked=${k(n.override)}
							?disabled=${i || !n.switch_entity || !n.value_entity}
							@change=${this._onDelayOverride}
						/>
						${E.delayOverride}
					</label>
					${n.override ? b`<span>
									<input
										type="number"
										class="chunk-delay"
										aria-label=${E.delayOverride}
										min=${n.min}
										max=${n.max}
										step=${co}
										.value=${k(String(n.value))}
										?disabled=${i}
										@change=${this._onDelay}
									/>
									${E.delayUnit}
								</span>` : b`<span class="note">${E.delayDefault(n.default)}</span>`}
				</div>
				<div class="row">
					<label>
						<input
							type="checkbox"
							class="bitrate-override"
							.checked=${k(r.override)}
							?disabled=${i || !r.switch_entity || !r.value_entity}
							@change=${this._onBitrateOverride}
						/>
						${E.bitrateOverride}
					</label>
					${r.override ? b`<select
									class="bitrate"
									aria-label=${E.bitrateOverride}
									?disabled=${i}
									@change=${this._onBitrate}
								>
									${r.options.map((e) => b`<option
												value=${e}
												?selected=${e === r.value}
											>
												${e}
											</option>`)}
								</select>` : b`<span class="note">${E.bitrateDefault(r.default)}</span>`}
				</div>
				${this._error ? b`<p class="error" role="alert">${this._error}</p>` : x}
			</fieldset>
		`;
	}
	_onChunkOverride(e) {
		let t = this._expected ?? this.settings;
		if (!t) return;
		let n = e.target.checked;
		this._apply({
			...t,
			chunk_size: {
				...t.chunk_size,
				override: n
			}
		}, (e) => io(e, t, n ? t.chunk_size.value : null));
	}
	_onChunkSize(e) {
		let t = this._expected ?? this.settings;
		if (!t) return;
		let n = fo(e.target, t.chunk_size, so);
		n !== null && this._apply({
			...t,
			chunk_size: {
				...t.chunk_size,
				value: n
			}
		}, (e) => io(e, t, n));
	}
	_onDelayOverride(e) {
		let t = this._expected ?? this.settings;
		if (!t) return;
		let n = e.target.checked;
		this._apply({
			...t,
			chunk_delay: {
				...t.chunk_delay,
				override: n
			}
		}, (e) => ao(e, t, n ? t.chunk_delay.value : null));
	}
	_onDelay(e) {
		let t = this._expected ?? this.settings;
		if (!t) return;
		let n = fo(e.target, t.chunk_delay, co);
		n !== null && this._apply({
			...t,
			chunk_delay: {
				...t.chunk_delay,
				value: n
			}
		}, (e) => ao(e, t, n));
	}
	_onBitrateOverride(e) {
		let t = this._expected ?? this.settings;
		if (!t) return;
		let n = e.target.checked;
		this._apply({
			...t,
			bitrate: {
				...t.bitrate,
				override: n
			}
		}, (e) => oo(e, t, n ? t.bitrate.value : null));
	}
	_onBitrate(e) {
		let t = this._expected ?? this.settings;
		if (!t) return;
		let n = e.target.value;
		this._apply({
			...t,
			bitrate: {
				...t.bitrate,
				value: n
			}
		}, (e) => oo(e, t, n));
	}
	async _apply(e, t) {
		let n = this.hass;
		if (!n || this._busy) this.requestUpdate();
		else {
			this._busy = !0, this._error = void 0, this._expected = e, clearTimeout(this._settleTimer);
			try {
				await t(n), this._expected === e && (this._settleTimer = setTimeout(() => {
					this._dropExpected(), this._error = E.settingsNotApplied;
				}, lo));
			} catch (e) {
				this._dropExpected(), this._error = E.settingsFailed(T(e));
			} finally {
				this._busy = !1;
			}
		}
	}
	_dropExpected() {
		clearTimeout(this._settleTimer), this._settleTimer = void 0, this._expected = void 0;
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._dropExpected();
	}
};
O([C({ attribute: !1 })], po.prototype, "hass", void 0), O([C({ attribute: !1 })], po.prototype, "settings", void 0), O([C({ type: Boolean })], po.prototype, "disabled", void 0), O([w()], po.prototype, "_busy", void 0), O([w()], po.prototype, "_error", void 0), O([w()], po.prototype, "_expected", void 0);
// node_modules/lit-html/directives/keyed.js
var mo = $t(class extends en {
	constructor() {
		super(...arguments), this.key = x;
	}
	render(e, t) {
		return this.key = e, t;
	}
	update(e, [t, n]) {
		return t !== this.key && (ln(e), this.key = t), n;
	}
}), ho = "ha-yaml-editor", go;
function _o(e) {
	if (customElements.get(ho)) return Promise.resolve();
	if (!go) {
		let t = customElements.get("ha-selector") ? Object.assign(document.createElement("ha-selector"), {
			hass: e,
			selector: { object: {} }
		}) : void 0;
		t && (t.hidden = !0, document.body.append(t)), go = Promise.race([customElements.whenDefined(ho).then(() => void 0), new Promise((e) => setTimeout(e, 1e4))]).finally(() => t?.remove());
	}
	return go;
}
var Q = class extends S {
	constructor(...e) {
		super(...e), this.disabled = !1, this.active = !1, this.compact = !1, this.entitiesOnly = !1, this._voices = [], this._voice = "", this._voicesLoading = !1, this._message = "", this._yamlEditor = !!customElements.get(ho), this._advancedOpen = !1, this._yamlEditorWait = !1, this._yamlEditorRun = 0, this._previewing = !1, this._loading = !1, this._voicesRequest = 0;
	}
	static {
		this.styles = [D, o`
			:host {
				display: block;
			}

			:host([hidden]) {
				display: none;
			}

			label.field {
				display: block;
				margin: 16px 0 4px;
				font-size: 14px;
				font-weight: 500;
				color: var(--secondary-text-color);
			}

			.row {
				display: flex;
				flex-wrap: wrap;
				gap: 8px 12px;
			}

			.row > div {
				flex: 1 1 160px;
				min-width: 0;
			}

			select,
			textarea {
				box-sizing: border-box;
				width: 100%;
				font: inherit;
				font-size: 16px;
				color: var(--primary-text-color);
				background: var(--card-background-color, #fff);
				border: 1px solid var(--divider-color);
				border-radius: 4px;
				padding: 8px;
			}

			textarea {
				resize: vertical;
			}

			details {
				margin-top: 12px;
			}

			.part[hidden] {
				display: none;
			}

			.visually-hidden {
				position: absolute;
				margin: -1px;
				padding: 0;
				border: 0;
				width: 1px;
				height: 1px;
				overflow: hidden;
				clip-path: inset(50%);
				white-space: nowrap;
			}

			ha-yaml-editor.locked {
				opacity: 0.6;
				pointer-events: none;
			}

			summary {
				font-size: 14px;
				color: var(--secondary-text-color);
				cursor: pointer;
			}

			.hint {
				margin: 4px 0 0;
				font-size: 12px;
				color: var(--secondary-text-color);
			}

			.problem,
			.error {
				color: var(--error-color, #db4437);
			}

			.preview {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 8px;
				margin-top: 12px;
			}

			.preview button {
				display: inline-flex;
				align-items: center;
				gap: 6px;
				font: inherit;
				font-size: 14px;
				font-weight: 500;
				color: var(--primary-color);
				background: transparent;
				border: 1px solid var(--divider-color);
				border-radius: 4px;
				padding: 6px 12px;
				cursor: pointer;
			}

			.preview button:disabled {
				color: var(--disabled-text-color, #999);
				cursor: default;
			}

			audio {
				width: 100%;
				max-width: 320px;
				height: 36px;
			}
		`];
	}
	clearMessage() {
		this.stopPreview(), this._message = "", this._previewError = void 0, this._previewed = void 0, this._changed();
	}
	reset() {
		this.stopPreview(), this._message = "", this._yamlOptions = void 0, this._yamlEditorRun++, this._advancedOpen = !1, this._previewError = void 0, this._previewed = void 0, this._loading || (this._engines = void 0, this._loadError = void 0), this._changed();
	}
	stopPreview() {
		this.pausePreview(), this._previewSrc = void 0;
	}
	pausePreview() {
		this._previewAbort?.abort(), this._previewAbort = void 0, this._previewing = !1, this.renderRoot.querySelector("audio")?.pause();
	}
	willUpdate(e) {
		if (this.active && this.hass && this._engines === void 0 && this._loadEngines(), e.has("preferredEngine") && this._engines?.length) {
			let e = Zn(this.hass?.user?.id), t = this.preferredEngine ?? e.engine, n = this._engines.find((e) => e.engine_id === t) ?? (this.preferredEngine ? void 0 : this._engines[0]);
			n && n.engine_id !== this._engine && this._selectEngine(n, n.engine_id === e.engine ? e : {});
		}
		e.has("compact") && this.compact && this.stopPreview(), this.active && !this.compact && this.hass && !this._yamlEditor && (customElements.get(ho) ? this._yamlEditor = !0 : this._yamlEditorWait || (this._yamlEditorWait = !0, _o(this.hass).then(() => {
			this._yamlEditor = customElements.get(ho) ? !0 : "missing";
		})));
	}
	updated() {
		for (let [e, t] of [
			["select.engine", this._engine],
			["select.language", this._language],
			["select.voice", this._voice]
		]) {
			let n = this.renderRoot.querySelector(e);
			n && t !== void 0 && n.value !== t && (n.value = t);
		}
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this.stopPreview();
	}
	async _loadEngines() {
		let e = this.hass;
		if (e && !this._loading) {
			this._loading = !0, this._loadError = void 0;
			try {
				let t = await Vn(e), n = this.entitiesOnly ? t.filter((e) => e.engine_id.startsWith("tts.")) : t, r = Zn(e.user?.id), i = n.find((e) => e.engine_id === this.preferredEngine) ?? n.find((e) => e.engine_id === r.engine) ?? n[0];
				this._engines = n, i ? this._selectEngine(i, i.engine_id === r.engine ? r : {}) : (this._voicesRequest++, this._voicesLoading = !1, this._engine = void 0, this._language = void 0, this._voices = [], this._voice = "");
			} catch (e) {
				this._engines = [], this._loadError = E.ttsLoadFailed(T(e));
			} finally {
				this._loading = !1, this._changed();
			}
		}
	}
	_selectEngine(e, t = {}, n = !1) {
		this._engine = e.engine_id, this._language = Wn(e.languages, [t.language, this.hass?.language], this.hass?.config?.country ?? void 0), this._loadVoices(t.voice, n);
	}
	async _loadVoices(e, t = !1) {
		let n = this.hass, r = this._engine, i = this._language, a = ++this._voicesRequest;
		if (this._voices = [], this._voice = "", !n || !r || !i) {
			this._voicesLoading = !1, this._changed();
			return;
		}
		this._voicesLoading = !0, this._changed();
		let o = [];
		try {
			o = await Hn(n, r, i);
		} catch {}
		a === this._voicesRequest && (this._voicesLoading = !1, this._voices = o, this._voice = o.some((t) => t.voice_id === e) ? e ?? "" : "", t && this._remember(), this._changed());
	}
	get _currentEngine() {
		return this._engines?.find((e) => e.engine_id === this._engine);
	}
	render() {
		let e = this._engines;
		if (e === void 0) return b`<p class="hint">${E.ttsLoading}</p>`;
		if (this._loadError) return b`<p class="error" role="alert">${this._loadError}</p>`;
		if (!e.length) return b`<p class="hint">${this._noEngines}</p>`;
		let t = this._options(), n = "problem" in t ? t.problem : void 0;
		return b`
			<div class="part" ?hidden=${this.compact}>${this._renderChoices()}</div>
			<label class="field ${this.compact ? "visually-hidden" : ""}" for="message"
				>${E.ttsMessage}</label
			>
			<textarea
				id="message"
				class="message"
				rows=${this.compact ? 2 : 3}
				.value=${k(this._message)}
				?disabled=${this.disabled}
				@input=${this._onMessage}
			></textarea>
			${this.compact ? this._renderCompactOptions(n) : x}
			<div class="part" ?hidden=${this.compact}>${this._renderMore(n)}</div>
		`;
	}
	_renderChoices() {
		let e = this._engines ?? [], t = this._currentEngine?.languages ?? [];
		return b`
			<div class="row">
				<div>
					<label class="field" for="engine">${E.ttsEngine}</label>
					<select
						id="engine"
						class="engine"
						?disabled=${this.disabled}
						@change=${this._onEngine}
					>
						${e.map((e) => b`<option
								value=${e.engine_id}
								?selected=${e.engine_id === this._engine}
							>
								${e.name}
							</option>`)}
					</select>
				</div>
				${t.length ? b`<div>
								<label class="field" for="language">${E.ttsLanguage}</label>
								<select
									id="language"
									class="language"
									?disabled=${this.disabled}
									@change=${this._onLanguage}
								>
									${t.map((e) => b`<option
											value=${e}
											?selected=${e === this._language}
										>
											${e}
										</option>`)}
								</select>
							</div>` : x}
				${this._voices.length ? b`<div>
								<label class="field" for="voice">${E.ttsVoice}</label>
								<select
									id="voice"
									class="voice"
									?disabled=${this.disabled}
									@change=${this._onVoice}
								>
									<option value="" ?selected=${this._voice === ""}>
										${E.ttsVoiceDefault}
									</option>
									${this._voices.map((e) => b`<option
											value=${e.voice_id}
											?selected=${e.voice_id === this._voice}
										>
											${e.name}
										</option>`)}
								</select>
							</div>` : x}
			</div>
		`;
	}
	_renderCompactOptions(e) {
		let t = this._options();
		return e ? b`<p class="hint problem" role="status">${vo(e)}</p>` : "options" in t && Object.keys(t.options).length ? b`<p class="hint">${E.ttsCompactOptions}</p>` : x;
	}
	_renderMore(e) {
		let t = this.speech;
		return b`
			<details ?open=${this._advancedOpen} @toggle=${this._onToggleAdvanced}>
				<summary>${E.ttsAdvanced}</summary>
				${this._yamlEditor === !0 ? this._renderYamlEditor() : b`<p class="hint">
								${this._yamlEditor === "missing" ? E.ttsOptionsEditorMissing : E.ttsOptionsEditorLoading}
							</p>`}
				<p
					id="options-hint"
					class="hint ${e ? "problem" : ""}"
				>
					${e || this._yamlEditor !== !0 ? x : E.ttsOptionsHint}
					<span role="status"
						>${e ? vo(e) : x}</span
					>
				</p>
			</details>
			<div class="preview">
				<button
					class="preview-button"
					title=${E.ttsPreviewTitle}
					?disabled=${this.disabled || this._previewing || !t || this._previewed === JSON.stringify(t)}
					aria-describedby="preview-note"
					@click=${this._preview}
				>
					<ha-icon icon="mdi:play-circle-outline"></ha-icon>
					${this._previewing ? E.ttsPreviewing : E.ttsPreview}
				</button>
				${this._previewSrc ? b`<audio
								controls
								autoplay
								aria-label=${E.ttsPreview}
								src=${this._previewSrc}
								@error=${this._onPreviewAudioError}
							></audio>` : x}
			</div>
			<p class="hint" id="preview-note">${E.ttsPreviewNote}</p>
			${this._previewError ? b`<p class="error" role="alert">${this._previewError}</p>` : x}
		`;
	}
	_renderYamlEditor() {
		return mo(this._yamlEditorRun, b`<ha-yaml-editor
				class="options ${this.disabled ? "locked" : ""}"
				.hass=${this.hass}
				.readOnly=${this.disabled}
				in-dialog
				disable-fullscreen
				@value-changed=${this._onYamlOptions}
			></ha-yaml-editor>`);
	}
	_options() {
		return this._yamlOptions ?? { options: {} };
	}
	get speech() {
		return this._problem() === void 0 ? this._speech() : void 0;
	}
	_speech() {
		let e = this._options();
		if (!this._engine || "problem" in e) return;
		let t = this._message.trim(), n = Kn(this._voice || void 0, e.options);
		return {
			tts_entity: this._engine,
			message: t,
			...this._language ? { language: this._language } : {},
			...n ? { tts_options: n } : {}
		};
	}
	get _noEngines() {
		return this.entitiesOnly ? E.ttsNoEntityEngines : E.ttsNoEngines;
	}
	_problem() {
		if (this._engines === void 0) return E.ttsLoading;
		if (this._loadError) return this._loadError;
		if (!this._engine) return this._noEngines;
		if (this._voicesLoading) return E.ttsVoicesLoading;
		if (!this._message.trim()) return E.ttsNoMessage;
		let e = this._options();
		if ("problem" in e) return vo(e.problem);
	}
	_changed() {
		let e = this._problem();
		this.dispatchEvent(new CustomEvent("sk-tts-change", {
			detail: {
				speech: e === void 0 ? this._speech() : void 0,
				problem: e,
				problemShown: this._engines === void 0 || this._loadError !== void 0 || !this._engines.length,
				message: this._message
			},
			bubbles: !0,
			composed: !0
		}));
	}
	_remember() {
		Qn(this.hass?.user?.id, {
			engine: this._engine,
			language: this._language,
			voice: this._voice || void 0
		});
	}
	_onEngine(e) {
		let t = e.target.value, n = this._engines?.find((e) => e.engine_id === t);
		n && (this._selectEngine(n, { language: this._language }, !0), this._remember()), this._changed();
	}
	_onLanguage(e) {
		this._language = e.target.value, this._loadVoices(this._voice, !0), this._remember(), this._changed();
	}
	_onVoice(e) {
		this._voice = e.target.value, this._remember(), this._changed();
	}
	_onMessage(e) {
		this._message = e.target.value, this._changed();
	}
	_onToggleAdvanced(e) {
		this._advancedOpen = e.target.open;
	}
	_onYamlOptions(e) {
		e.stopPropagation(), this._yamlOptions = Gn(e.detail.value, e.detail.isValid), this._changed();
	}
	_onPreviewAudioError() {
		this._previewSrc = void 0, this._previewed = void 0, this._previewError = E.ttsPreviewFailed(E.ttsPreviewNoAudio);
	}
	async _preview() {
		let e = this.hass, t = this.speech;
		if (!e || !t || this._previewing) return;
		let n = new AbortController();
		this._previewAbort = n, this._previewing = !0, this._previewError = void 0;
		let r = JSON.stringify(t);
		try {
			let i = await Jn(e, t, n.signal);
			n.signal.aborted || (this._previewSrc = i, this._previewed = r);
		} catch (e) {
			n.signal.aborted || (this._previewError = E.ttsPreviewFailed(T(e)));
		} finally {
			this._previewAbort === n && (this._previewAbort = void 0, this._previewing = !1);
		}
	}
};
O([C({ attribute: !1 })], Q.prototype, "hass", void 0), O([C({ type: Boolean })], Q.prototype, "disabled", void 0), O([C({ type: Boolean })], Q.prototype, "active", void 0), O([C({ type: Boolean })], Q.prototype, "compact", void 0), O([C({ attribute: !1 })], Q.prototype, "preferredEngine", void 0), O([C({
	type: Boolean,
	attribute: "entities-only"
})], Q.prototype, "entitiesOnly", void 0), O([w()], Q.prototype, "_engines", void 0), O([w()], Q.prototype, "_loadError", void 0), O([w()], Q.prototype, "_engine", void 0), O([w()], Q.prototype, "_language", void 0), O([w()], Q.prototype, "_voices", void 0), O([w()], Q.prototype, "_voice", void 0), O([w()], Q.prototype, "_voicesLoading", void 0), O([w()], Q.prototype, "_message", void 0), O([w()], Q.prototype, "_yamlOptions", void 0), O([w()], Q.prototype, "_yamlEditor", void 0), O([w()], Q.prototype, "_advancedOpen", void 0), O([w()], Q.prototype, "_previewing", void 0), O([w()], Q.prototype, "_previewSrc", void 0), O([w()], Q.prototype, "_previewError", void 0);
function vo(e) {
	return e === "yaml" ? E.ttsOptionsYaml : E.ttsOptionsMapping;
}
// src/api/upload-queue.ts
var yo = 1, bo = class {
	constructor(e, t) {
		this._deps = t, this._running = !1, this._stopping = !1, this._listeners = /* @__PURE__ */ new Set(), this._done = Promise.resolve(), this._items = e.map((e) => ({
			id: yo++,
			file: e.file,
			filename: e.filename,
			status: "queued"
		})), this._snapshot = this._makeSnapshot();
	}
	get snapshot() {
		return this._snapshot;
	}
	get running() {
		return this._running;
	}
	get done() {
		return this._done;
	}
	subscribe(e) {
		return this._listeners.add(e), () => this._listeners.delete(e);
	}
	start() {
		return this._running || (this._done = this._run()), this._done;
	}
	cancel() {
		this._running && (this._stopping = !0, this._abort?.abort(), this._items = this._items.map((e) => e.status === "queued" ? {
			...e,
			status: "cancelled"
		} : e), this._changed());
	}
	retry(e) {
		this._requeue((t) => t.id === e);
	}
	retryAll() {
		this._requeue(() => !0);
	}
	_requeue(e) {
		let t = !1;
		this._items = this._items.map((n) => e(n) && (n.status === "failed" || n.status === "cancelled") ? (t = !0, {
			...n,
			status: "queued",
			error: void 0
		}) : n), t && (this._changed(), this.start());
	}
	async _run() {
		this._running = !0, this._stopping = !1, this._orderError = void 0, this._changed();
		try {
			let e = await this._readFiles(), t = new Set(this._addedIndices()), n = e?.file_order.filter((e) => !t.has(e)), r = new Set(e?.files.map((e) => e.name) ?? []);
			for (;;) {
				let e = this._items.find((e) => e.status === "queued");
				if (!e || this._stopping) break;
				await this._sendOne(e.id, r);
			}
			n && await this._fixOrder(n);
		} finally {
			this._running = !1, this._stopping = !1, this._abort = void 0, this._items = this._items.map((e) => e.status === "queued" ? {
				...e,
				status: "cancelled"
			} : e), this._changed();
		}
	}
	async _sendOne(e, t) {
		let n = this._update(e, { status: "preparing" }), r = n.filePath;
		if (r === void 0) {
			let t = new AbortController();
			this._abort = t;
			try {
				r = await this._deps.upload(n.file, t.signal);
			} catch (n) {
				this._update(e, t.signal.aborted ? { status: "cancelled" } : {
					status: "failed",
					error: T(n)
				});
				return;
			} finally {
				this._abort = void 0;
			}
			if (t.signal.aborted) {
				this._update(e, {
					status: "cancelled",
					filePath: r
				});
				return;
			}
		}
		n = this._update(e, {
			status: "uploading",
			filePath: r
		});
		try {
			let i = await this._deps.send(r, n.filename);
			this._update(e, {
				status: "done",
				fileIndex: i?.file_index ?? null,
				added: !t.has(i?.filename ?? n.filename)
			});
		} catch (t) {
			this._update(e, {
				status: "failed",
				error: T(t)
			});
		}
	}
	_addedIndices() {
		return this._items.filter((e) => e.status === "done" && e.added && typeof e.fileIndex == "number").map((e) => e.fileIndex);
	}
	async _fixOrder(e) {
		let t = this._addedIndices();
		if (!t.length) return;
		let n = await this._readFiles();
		if (!n) {
			this._orderError = "the file list couldn't be read";
			return;
		}
		let r = Fa(e, t, new Set(n.files.map((e) => e.file_index)));
		if (!ja(r, n.file_order)) try {
			await this._deps.writeOrder(r);
		} catch (e) {
			this._orderError = T(e);
		}
	}
	async _readFiles() {
		try {
			return await this._deps.files();
		} catch {
			return;
		}
	}
	_update(e, t) {
		let n;
		return this._items = this._items.map((r) => r.id === e ? (n = {
			...r,
			...t
		}, n) : r), this._changed(), n;
	}
	_makeSnapshot() {
		return {
			items: this._items,
			running: this._running,
			stopping: this._stopping,
			orderError: this._orderError
		};
	}
	_changed() {
		this._snapshot = this._makeSnapshot();
		for (let e of [...this._listeners]) e();
		jo();
	}
};
function xo(e) {
	let { items: t } = e, n = (e) => t.filter((t) => t.status === e).length, r = t.findIndex((e) => e.status === "preparing" || e.status === "uploading"), i = n("done"), a = n("failed"), o = n("cancelled");
	return {
		total: t.length,
		finished: i + a + o,
		done: i,
		failed: a,
		cancelled: o,
		current: r === -1 ? null : r + 1
	};
}
var So = /* @__PURE__ */ new Map(), Co = /* @__PURE__ */ new Set(), wo = (e) => So.get(e);
function To(e, t) {
	return So.set(e, t), t.start();
}
function Eo(e) {
	let t = So.get(e);
	t && !t.running && (So.delete(e), jo());
}
function Do() {
	for (let [e, t] of So) if (t.running) return e;
}
function Oo(e) {
	return Co.add(e), () => Co.delete(e);
}
var ko = (e) => {
	e.preventDefault(), e.returnValue = "";
}, Ao = !1;
function jo() {
	let e = Do() !== void 0;
	e !== Ao && typeof window < "u" && (Ao = e, e ? window.addEventListener("beforeunload", ko) : window.removeEventListener("beforeunload", ko));
	for (let e of [...Co]) e();
}
// src/components/sk-upload-queue.ts
var Mo = class extends S {
	static {
		this.styles = [D, o`
			:host {
				display: block;
			}

			section {
				margin: 8px 0;
				padding: 8px 12px;
				border: 1px solid var(--divider-color);
				border-radius: 8px;
			}

			.head {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 8px;
			}

			.title {
				flex: 1;
				min-width: 0;
				font-weight: 500;
			}

			.note {
				margin: 4px 0 0;
				font-size: 12px;
			}

			ol {
				margin: 8px 0 0;
				padding: 0;
				list-style: none;
			}

			li {
				display: flex;
				align-items: center;
				gap: 8px;
				padding: 4px 0;
				font-size: 14px;
				border-top: 1px solid var(--divider-color);
			}

			.name {
				flex: 1;
				min-width: 0;
				overflow: hidden;
				text-overflow: ellipsis;
				white-space: nowrap;
			}

			.state {
				font-size: 12px;
				text-align: right;
			}

			.state.failed,
			.error {
				color: var(--error-color, #db4437);
			}

			.state.done {
				color: var(--success-color, #43a047);
			}

			.error {
				flex-basis: 100%;
				font-size: 12px;
				word-break: break-word;
			}

			li.failed {
				flex-wrap: wrap;
			}

			.track {
				width: 80px;
				height: 6px;
				border-radius: 3px;
				background: var(--secondary-background-color, #e0e0e0);
				overflow: hidden;
			}

			.fill {
				height: 100%;
				background: var(--primary-color);
				transition: width 0.3s;
			}

			button {
				font: inherit;
				font-size: 13px;
				color: var(--primary-color);
				background: transparent;
				border: 1px solid var(--divider-color);
				border-radius: 4px;
				padding: 4px 10px;
				cursor: pointer;
			}

			button:disabled {
				color: var(--disabled-text-color, #999);
				cursor: default;
			}
		`];
	}
	render() {
		let e = this.snapshot;
		if (!e?.items.length) return x;
		let t = xo(e), n = t.failed + t.cancelled, r = !e.stopping && this.retryBlocked === void 0 && n > 0;
		return b`
			<section aria-label=${E.queueStarting(t.total)}>
				<div class="head">
					<span class="title" role="status">${this._title(e)}</span>
					${e.running ? b`<button
									class="cancel"
									?disabled=${e.stopping}
									@click=${this._cancel}
								>
									${E.queueCancel}
								</button>` : x}
					${n > 1 || !e.running && n > 0 ? b`<button
									class="retry-all"
									title=${this.retryBlocked ?? E.queueRetryAll}
									?disabled=${!r}
									@click=${() => this._retry()}
								>
									${E.queueRetryAll}
								</button>` : x}
					${e.running ? x : b`<button class="dismiss" @click=${this._dismiss}>
									${E.queueDismiss}
								</button>`}
				</div>
				${e.running ? b`<p class="note secondary">${E.queueNote}</p>` : x}
				${e.orderError ? b`<p class="note error" role="alert">
								${E.queueOrderFailed(e.orderError)}
							</p>` : x}
				<ol>
					${e.items.map((e) => this._renderItem(e, r))}
				</ol>
			</section>
		`;
	}
	_title(e) {
		let t = xo(e);
		return e.running ? e.stopping ? E.queueStopping : t.current === null ? E.queueStarting(t.total) : E.queueSending(t.current, t.total) : [
			E.queueSent(t.done, t.total),
			t.failed ? E.queueFailedCount(t.failed) : "",
			t.cancelled ? E.queueCancelledCount(t.cancelled) : ""
		].filter(Boolean).join(", ");
	}
	_renderItem(e, t) {
		let n = E.queueStatus[e.status];
		return b`<li class=${e.status} data-id=${e.id}>
			<span class="name" title=${e.file.name}>${e.filename}</span>
			${e.status === "uploading" ? this._renderProgress(e) : x}
			<span class="state ${e.status}">
				${e.status === "done" && e.added === !1 ? `${n} (${E.queueReplaced})` : n}
			</span>
			${e.status === "failed" || e.status === "cancelled" ? b`<button
							class="retry"
							title=${this.retryBlocked ?? E.queueRetry}
							?disabled=${!t}
							@click=${() => this._retry(e.id)}
						>
							${E.queueRetry}
						</button>` : x}
			${e.error ? b`<span class="error">${e.error}</span>` : x}
		</li>`;
	}
	_renderProgress(e) {
		let t = this.transfer;
		if (!t?.in_progress || t.filename !== e.filename) return x;
		let n = Math.max(0, Math.min(100, Math.round(t.progress)));
		return b`<span
				class="track"
				role="progressbar"
				aria-label=${E.transferSending(e.filename)}
				aria-valuemin="0"
				aria-valuemax="100"
				aria-valuenow=${n}
				><span class="fill" style="width: ${n}%"></span></span
			><span class="num secondary">${n}%</span>`;
	}
	_cancel() {
		this.dispatchEvent(new CustomEvent("sk-queue-cancel", {
			bubbles: !0,
			composed: !0
		}));
	}
	_retry(e) {
		this.dispatchEvent(new CustomEvent("sk-queue-retry", {
			detail: { id: e },
			bubbles: !0,
			composed: !0
		}));
	}
	_dismiss() {
		this.dispatchEvent(new CustomEvent("sk-queue-dismiss", {
			bubbles: !0,
			composed: !0
		}));
	}
};
O([C({ attribute: !1 })], Mo.prototype, "snapshot", void 0), O([C({ attribute: !1 })], Mo.prototype, "transfer", void 0), O([C({ attribute: !1 })], Mo.prototype, "retryBlocked", void 0);
// src/api/types.ts
function No(e) {
	return e.device_id ? { device_id: e.device_id } : { entry_id: e.entry_id };
}
var Po = 3e3, Fo = 5e3, Io = 8e3, Lo = (e, t) => `${e}:${t}`, $ = class extends S {
	constructor(...e) {
		super(...e), this.narrow = !1, this.compact = !1, this.details = !1, this.liveOpen = !1, this.named = !1, this._busy = /* @__PURE__ */ new Set(), this._refreshing = !1, this._cancelling = !1, this._formatting = !1, this._files = new gt(this), this._playback = new bt(this, (e) => this._toast(E.playNotStarted(e))), this._dragging = !1, this._saveEdit = async (e, t) => {
			let n = this.hass, r = this._actionTarget, i = this._payload?.entry_id;
			if (!n || !r || !i) throw Error(E.editWaiting);
			let a = this._playback.playing;
			if (a?.entry_id === i) {
				try {
					await $e(n, r, a.file_index);
				} catch {}
				this._playback.drop(a);
			}
			let o = Lo(i, (this._payload?.files.find((t) => t.name === e.name) ?? e).file_index);
			this._setBusy(o, !0);
			try {
				await nt(n, r, e.name, t);
			} finally {
				this._setBusy(o, !1);
			}
			this._toast(E.saved(e.name));
		}, this._applyJaw = async (e, t) => {
			let n = this.hass, r = this._actionTarget, i = this._payload?.entry_id;
			if (!n || !r || !i) throw Error(E.editWaiting);
			let a = this._playback.playing;
			if (a?.entry_id === i) {
				try {
					await $e(n, r, a.file_index);
				} catch {}
				this._playback.drop(a);
			}
			let o = Lo(i, (this._payload?.files.find((t) => t.name === e.name) ?? e).file_index);
			this._setBusy(o, !0);
			try {
				await ot(n, r, e.name, t);
			} finally {
				this._setBusy(o, !1);
			}
			this._toast(E.jawApplied(e.name));
		}, this._sendNew = (e) => {
			this._send(e);
		}, this._sendBatch = (e, t) => {
			let n = this.hass, r = this._actionTarget, i = this._payload?.entry_id, a = this.device?.upload_target;
			n && r && i && a && e.length && (Do() !== void 0 || this._sending !== void 0 ? this._toast(E.addBusy) : To(i, new bo(e, {
				upload: async (e, t) => {
					try {
						return await jn(n, a, e, t);
					} catch (e) {
						throw t.aborted ? e : Error(cr(e));
					}
				},
				send: (e, i) => it(n, r, e, i, t),
				files: () => pt(n, r),
				writeOrder: async (e) => {
					let t = this._playback.playing;
					if (t?.entry_id === i) {
						try {
							await $e(n, r, t.file_index);
						} catch {}
						this._playback.drop(t);
					}
					await rt(n, r, { file_indices: e });
				}
			})));
		}, this._onLiveError = (e) => this._toast(e);
	}
	connectedCallback() {
		super.connectedCallback(), this._unsubscribeQueues = Oo(() => this.requestUpdate());
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._unsubscribeQueues?.(), this._unsubscribeQueues = void 0, clearTimeout(this._highlightTimer), this._highlightTimer = void 0, this._highlight = void 0, this._writeOrder();
	}
	willUpdate(e) {
		let t = this.device;
		this._files.setTarget(t ? this.hass : void 0, t ? No(t) : {}), this._playback.follow(this._files.payload), this._settleOrder();
	}
	_settleOrder() {
		let e = this._order?.written;
		e && this._files.payload !== e.seen && this._dropOrder();
	}
	_dropOrder() {
		clearTimeout(this._settleTimer), this._settleTimer = void 0, this._order = void 0;
	}
	static {
		this.styles = [D, o`
			:host {
				display: block;
			}

			ha-card {
				padding: 8px 16px 16px;
			}

			:host([narrow]) ha-card {
				padding: 8px 12px 12px;
			}

			.status {
				display: flex;
				flex-wrap: wrap;
				gap: 8px;
				align-items: center;
				margin-bottom: 8px;
			}

			.dot {
				width: 10px;
				height: 10px;
				border-radius: 50%;
				background: var(--disabled-text-color, #999);
			}

			.dot.live {
				background: var(--success-color, #4caf50);
			}

			.dot.unavailable,
			.dot.reloading {
				background: var(--warning-color, #ffa600);
			}

			.dot.error {
				background: var(--error-color, #db4437);
			}

			.warning {
				color: var(--warning-color, #ffa600);
			}

			.error {
				color: var(--error-color, #db4437);
			}

			.spacer {
				flex: 1;
			}

			.toggle {
				display: inline-flex;
				align-items: center;
				gap: 4px;
				font-size: 14px;
				cursor: pointer;
			}

			button.refresh,
			button.add,
			button.format {
				display: inline-flex;
				align-items: center;
				gap: 4px;
				font: inherit;
				font-size: 14px;
				color: var(--primary-color);
				background: transparent;
				border: 1px solid var(--divider-color);
				border-radius: 4px;
				padding: 4px 12px 4px 8px;
				cursor: pointer;
			}

			:host([narrow]) button.refresh,
			:host([narrow]) button.add,
			:host([narrow]) button.format {
				padding: 4px;
			}

			:host([narrow]) button.refresh .label,
			:host([narrow]) button.add .label,
			:host([narrow]) button.format .label {
				display: none;
			}

			button.format {
				color: var(--error-color, #db4437);
			}

			button.refresh:disabled,
			button.add:disabled,
			button.format:disabled {
				color: var(--disabled-text-color, #999);
				cursor: default;
			}

			@media (prefers-reduced-motion: no-preference) {
				.spin {
					animation: spin 1s linear infinite;
				}
			}

			@keyframes spin {
				to {
					transform: rotate(360deg);
				}
			}

			.notice {
				margin: 8px 0;
			}

			.notice.reading {
				color: var(--secondary-text-color);
			}

			sk-live-controls {
				margin-bottom: 8px;
				border-bottom: 1px solid var(--divider-color);
			}

			sk-file-table.stale {
				opacity: 0.5;
			}
		`];
	}
	render() {
		let e = this.device;
		return e ? b`<ha-card>${this._renderBody(e)}</ha-card>` : x;
	}
	_renderBody(e) {
		let { status: t, error: n } = this._files, r = this._payload, i = t === "live" && r !== void 0, a = r?.transfer, o = a?.in_progress === !0, s = i && r.refreshing, c = !i || !r.available || !this._actionTarget, l = this._addBlockedReason(i, r), u = this._formatBlockedReason(i, r, l);
		return b`
			<div class="status">
				<span class="dot ${i && !r.available ? "unavailable" : t}"></span>
				<strong>${r?.name ?? e.name}</strong>
				<span class="secondary">${E.status[t]}</span>
				<span class="spacer"></span>
				${r ? this._renderStorage(r) : x}
				<label class="toggle" title=${E.detailsTitle}>
					<input
						type="checkbox"
						.checked=${this.details}
						@change=${this._onDetailsChange}
					/>
					${E.details}
				</label>
				<button
					class="refresh"
					title=${E.refreshTitle}
					aria-label=${E.refresh}
					?disabled=${!i || this._refreshing || s || o}
					@click=${this._refresh}
				>
					<ha-icon
						class=${this._refreshing || s ? "spin" : ""}
						icon="mdi:refresh"
					></ha-icon>
					<span class="label">${E.refresh}</span>
				</button>
				<button
					class="add"
					title=${l ?? E.addFileTitle}
					aria-label=${E.addFile}
					?disabled=${l !== void 0}
					@click=${this._openAddDialog}
				>
					<ha-icon icon="mdi:plus"></ha-icon>
					<span class="label">${E.addFile}</span>
				</button>
				<button
					class="format"
					title=${u ?? E.formatTitle}
					aria-label=${E.format}
					?disabled=${u !== void 0}
					@click=${this._format}
				>
					<ha-icon
						class=${this._formatting ? "spin" : ""}
						icon=${this._formatting ? "mdi:loading" : "mdi:delete-forever"}
					></ha-icon>
					<span class="label">${E.format}</span>
				</button>
			</div>
			${n ? b`<p class="error">${n}</p>` : x}
			${t === "reloading" ? b`<p class="notice warning">${E.reloadingNotice}</p>` : x}
			${i && !r.available ? b`<p class="notice warning">${E.unavailable}</p>` : x}
			${i && r.available && !this._actionTarget ? b`<p class="notice warning">${E.noDeviceId}</p>` : x}
			${s && r.available ? b`<p class="notice reading" role="status">
							${E.readingFiles}
						</p>` : x}
			${this._renderSmallChunks(i, r)}
			${r ? b`<sk-live-controls
							.hass=${this.hass}
							.profile=${r.device_profile}
							.controls=${r.live_controls}
							?open=${this.liveOpen}
							?narrow=${this.compact}
							.disabledReason=${!i || !r.available ? E.cardNotConnected : o ? E.liveBusyTransfer : void 0}
							.onError=${this._onLiveError}
						></sk-live-controls>` : x}
			<sk-transfer-bar
				.transfer=${a}
				?cancelling=${this._cancelling}
				?disabled=${c}
				@sk-cancel=${this._cancelTransfer}
			></sk-transfer-bar>
			${r && wo(r.entry_id) ? b`<sk-upload-queue
							.snapshot=${wo(r.entry_id)?.snapshot}
							.transfer=${a}
							.retryBlocked=${this._retryBlockedReason(i, r)}
							@sk-queue-cancel=${this._cancelQueue}
							@sk-queue-retry=${this._retryQueue}
							@sk-queue-dismiss=${this._dismissQueue}
						></sk-upload-queue>` : x}
			${r && !(s && r.files.length === 0) ? b`<sk-file-table
							class=${i ? "" : "stale"}
							.profile=${r.device_profile}
							.rows=${ut(this._shownPayload(r))}
							.playing=${this._playback.playingIndex(r)}
							.remaining=${this._playback.remaining(r)}
							.highlight=${this._highlight?.entry_id === r.entry_id ? this._highlight.file_index : null}
							.busy=${this._busyIndices(r)}
							?disabled=${c}
							.disabledReason=${o ? E.transferBusy : s ? E.readingBusy : void 0}
							?narrow=${this.compact}
							?details=${this.details}
							?ordering=${this._orderSaving === r.entry_id}
							@sk-order=${this._onOrder}
							@sk-order-drag=${this._onOrderDrag}
							@sk-play=${this._onPlay}
							@sk-stop=${this._onStop}
							@sk-edit=${this._onEdit}
							@sk-delete=${this._onDelete}
						></sk-file-table>` : x}
			<sk-edit-dialog
				.profile=${r?.device_profile}
				.file=${this._editedFile(r)}
				.save=${this._saveEdit}
				.jaw=${r?.jaw}
				.applyJaw=${this._applyJaw}
				.readOnlyReason=${this._editBlockedReason(i, r)}
				?playing=${r !== void 0 && this._editing !== void 0 && this._playback.playingIndex(r) === this._editedFile(r)?.file_index}
				@sk-preview=${this._onPlay}
				@sk-preview-stop=${this._onStop}
				@sk-edit-closed=${this._onEditClosed}
			></sk-edit-dialog>
			<sk-add-file-dialog
				.hass=${this.hass}
				.profile=${r?.device_profile}
				.files=${r?.files ?? []}
				.uploadTarget=${e.upload_target}
				.readOnlyReason=${l}
				.send=${this._sendNew}
				.sendBatch=${this._sendBatch}
				.freeKb=${r?.capacity.free_kb ?? null}
				.transferSettings=${r?.transfer_settings}
				.jaw=${r?.jaw}
			></sk-add-file-dialog>
			<sk-confirm></sk-confirm>
		`;
	}
	_renderSmallChunks(e, t) {
		let n = t?.transfer_settings.chunk_size;
		return !e || !t?.available || !n || n.override || n.auto === null || n.auto >= 100 ? x : b`<p class="notice warning small-chunks">
			${E.smallChunksNotice(n.auto)}
		</p>`;
	}
	_renderStorage(e) {
		let t = dt(e.capacity.free_kb);
		return b`<span class="secondary storage">
			${t ? E.freeSpace(t) : E.freeSpaceUnknown} ·
			${E.fileCount(e.files.length)}
		</span>`;
	}
	get _payload() {
		let e = this._files.payload, t = this.device;
		return e && t && e.entry_id === t.entry_id ? e : void 0;
	}
	get _actionTarget() {
		let e = this._payload?.device_id ?? this.device?.device_id;
		return e ? { device_id: e } : void 0;
	}
	_shownPayload(e) {
		let t = this._order;
		return t && t.entry_id === e.entry_id ? Na(e, t.order) : e;
	}
	_onOrder(e) {
		let t = this._payload, n = this._actionTarget;
		t && n && this._orderSaving !== t.entry_id && (clearTimeout(this._settleTimer), this._settleTimer = void 0, this._order = {
			entry_id: t.entry_id,
			target: n,
			order: e.detail.order
		}, this._scheduleOrder());
	}
	_scheduleOrder() {
		clearTimeout(this._orderTimer), this._orderTimer = void 0, this._dragging || (this._orderTimer = setTimeout(() => this._writeOrder(), 600));
	}
	_onOrderDrag(e) {
		this._dragging = e.detail.dragging, this._order && !this._order.written && this._scheduleOrder();
	}
	async _writeOrder() {
		clearTimeout(this._orderTimer), this._orderTimer = void 0;
		let e = this._order, t = this.hass;
		if (!e || e.written || this._orderSaving !== void 0) return;
		let n = this._files.payload, r = n?.entry_id === e.entry_id ? n : void 0, i = r ? Pa(e.order, r) : e.order;
		if (!t || !i.length || r && ja(i, Aa(ut(r)))) this._dropOrder();
		else {
			this._orderSaving = e.entry_id;
			try {
				await this._sendOrder(t, e, i, n);
			} finally {
				this._orderSaving = void 0;
			}
		}
	}
	async _sendOrder(e, t, n, r) {
		let i;
		try {
			let r = this._playback.playing;
			if (r?.entry_id === t.entry_id) {
				try {
					await $e(e, t.target, r.file_index);
				} catch {}
				this._playback.drop(r);
			}
			i = (await rt(e, t.target, { file_indices: n }))?.file_order?.map((e) => e.file_index);
		} catch (e) {
			this._order === t && this._dropOrder(), this._toast(E.orderFailed(T(e)));
			return;
		}
		if (this._order !== t) return;
		let a = this._files.payload;
		i && !ja(n, i) || a !== r ? this._dropOrder() : (this._order = {
			...t,
			order: n,
			written: { seen: a }
		}, this._settleTimer = setTimeout(() => this._dropOrder(), Po));
	}
	_busyIndices(e) {
		return new Set(e.files.filter((t) => this._busy.has(Lo(e.entry_id, t.file_index))).map((e) => e.file_index));
	}
	_setBusy(e, t) {
		let n = new Set(this._busy);
		t ? n.add(e) : n.delete(e), this._busy = n;
	}
	async _fileAction(e, t, n) {
		let r = this.hass, i = this._actionTarget, a = this._payload?.entry_id;
		if (!r || !i || !a) return;
		let o = Lo(a, e.file_index);
		if (!this._busy.has(o)) {
			this._setBusy(o, !0);
			try {
				return await t(r, i), a;
			} catch (t) {
				this._toast(n(e.name, T(t)));
				return;
			} finally {
				this._setBusy(o, !1);
			}
		}
	}
	_onPlay(e) {
		this._play(e.detail.file);
	}
	async _play(e) {
		this._order && !this._order.written && await this._writeOrder();
		let t = this._playback.seen, n = await this._fileAction(e, (t, n) => Qe(t, n, e.file_index), E.playFailed);
		n && this.isConnected && this._playback.started(n, e, t);
	}
	async _onStop(e) {
		let { file: t } = e.detail, n = await this._fileAction(t, (e, n) => $e(e, n, t.file_index), E.stopFailed);
		n && this._clearPlaying(n, t);
	}
	_editedFile(e) {
		let t = this._editing;
		if (t && e && e.entry_id === t.entry_id) return e.files.find((e) => e.name === t.name) ?? null;
	}
	_editBlockedReason(e, t) {
		if (!e || !t) return this._files.status === "reloading" ? E.reloadingNotice : E.editWaiting;
		if (!t.available) return E.editDisconnected;
		if (!this._actionTarget) return E.noDeviceId;
		if (t.transfer.in_progress) return E.transferBusy;
		if (t.refreshing) return E.readingBusy;
	}
	async _onEdit(e) {
		let { file: t } = e.detail, n = this._payload?.entry_id, r = this._editDialog;
		n && r && (this._editing = {
			entry_id: n,
			name: t.name
		}, await r.open(t));
	}
	get _editDialog() {
		return this.renderRoot.querySelector("sk-edit-dialog");
	}
	_onEditClosed() {
		this._editing = void 0;
	}
	async _onDelete(e) {
		let { file: t } = e.detail, n = this.renderRoot.querySelector("sk-confirm");
		if (!n || !await n.ask({
			title: E.deleteTitle,
			message: E.deleteMessage(t.name),
			confirmLabel: E.delete,
			destructive: !0
		})) return;
		let r = await this._fileAction(t, (e, n) => tt(e, n, t.name), E.deleteFailed);
		r && (this._clearPlaying(r, t), this._toast(E.deleted(t.name)));
	}
	_clearPlaying(e, t) {
		this._playback.clear(e, t.file_index);
	}
	async _refresh() {
		let e = this.device;
		if (this.hass && e && !this._refreshing) {
			this._refreshing = !0;
			try {
				await ft(this.hass, No(e));
			} catch (e) {
				this._toast(E.refreshFailed(T(e)));
			} finally {
				this._refreshing = !1;
			}
		}
	}
	async _cancelTransfer() {
		let e = this._actionTarget;
		if (this.hass && e && !this._cancelling) {
			this._cancelling = !0;
			try {
				await ct(this.hass, e);
			} catch (e) {
				this._toast(E.transferCancelFailed(T(e)));
			} finally {
				this._cancelling = !1;
			}
		}
	}
	_formatBlockedReason(e, t, n) {
		if (n !== void 0) return n;
		if (t && this._playback.playingIndex(t) !== null) return E.formatPlaying;
		if (this._formatting) return E.formatting;
		if (e && t?.refreshing) return E.readingBusy;
	}
	async _format() {
		let e = this.hass, t = this._actionTarget, n = this._payload, r = this.renderRoot.querySelector("sk-confirm");
		if (e && t && n && r && !this._formatting && await r.ask({
			title: E.formatDialogTitle,
			message: E.formatMessage(n.name),
			confirmLabel: E.formatConfirm,
			destructive: !0
		}) && !this._formatting) {
			this._formatting = !0;
			try {
				await et(e, t), this._toast(E.formatted);
			} catch (e) {
				this._toast(E.formatFailed(T(e)));
			} finally {
				this._formatting = !1;
			}
		}
	}
	_addBlockedReason(e, t) {
		if (!e || !t) return this._files.status === "reloading" ? E.reloadingNotice : E.editWaiting;
		if (!t.available) return E.addDisconnected;
		if (!this._actionTarget) return E.noDeviceId;
		if (t.transfer.in_progress || this._sending !== void 0) return E.addBusy;
		let n = Do();
		if (n !== void 0) return n === t.entry_id ? E.addBusy : E.addBusyOther;
		if (this.sendingTo !== void 0) return this.sendingTo === t.entry_id ? E.addBusy : E.addBusyOther;
		if (t.refreshing) return E.readingBusy;
	}
	get _fileTable() {
		return this.renderRoot.querySelector("sk-file-table");
	}
	get _addDialog() {
		return this.renderRoot.querySelector("sk-add-file-dialog");
	}
	async _openAddDialog() {
		await this._addDialog?.open();
	}
	async _send(e) {
		let { filename: t } = e, n = this.hass, r = this._actionTarget, i = this._payload?.entry_id;
		if (!n || !r || !i) return;
		if (this._sending !== void 0 || this.sendingTo !== void 0) {
			this._toast(E.sendFailed(t, this.sendingTo !== void 0 && this.sendingTo !== i ? E.addBusyOther : E.addBusy));
			return;
		}
		this._sending = i, this.onSending?.(i, !0);
		let a;
		try {
			a = e.speech ? await at(n, r, {
				...e.speech,
				target_filename: t
			}, e.jaw) : await it(n, r, e.filePath, t, e.jaw);
		} catch (e) {
			this._toast(E.sendFailed(t, T(e)));
			return;
		} finally {
			this._sending = void 0, this.onSending?.(i, !1);
		}
		let o = a?.filename ?? t, s = a?.file_index ?? null;
		s === null || !this.isConnected ? this._toast(E.sent(o)) : (this._showNew(i, s), this._toast(E.sent(o), {
			text: E.playNow,
			action: () => this._playSent(i, s, o)
		}, Io));
	}
	_cancelQueue() {
		let e = this._payload?.entry_id;
		e && wo(e)?.cancel();
	}
	_retryQueue(e) {
		let t = this._payload;
		if (!t || this._retryBlockedReason(!0, t) !== void 0) return;
		let n = wo(t.entry_id);
		e.detail.id === void 0 ? n?.retryAll() : n?.retry(e.detail.id);
	}
	_dismissQueue() {
		let e = this._payload?.entry_id;
		e && Eo(e);
	}
	_retryBlockedReason(e, t) {
		if (!wo(t.entry_id)?.running) return this._addBlockedReason(e, t);
	}
	async _showNew(e, t) {
		clearTimeout(this._highlightTimer), this._highlightTimer = void 0, this._highlight && (this._highlight = void 0, await this.updateComplete, await this._fileTable?.updateComplete), this.isConnected && (this._highlight = {
			entry_id: e,
			file_index: t
		}, this._highlightTimer = setTimeout(() => {
			this._highlight = void 0, this._highlightTimer = void 0;
		}, Fo));
	}
	_playSent(e, t, n) {
		if (!this.isConnected || this._payload?.entry_id !== e) return;
		let r = this._payload.files.find((e) => e.file_index === t) ?? {
			file_index: t,
			name: n
		};
		this._play(r);
	}
	_onDetailsChange(e) {
		this.dispatchEvent(new CustomEvent("sk-details", {
			detail: { details: e.target.checked },
			bubbles: !0,
			composed: !0
		}));
	}
	_toast(e, t, n) {
		let r = this._payload?.name ?? this.device?.name, i = this.named || !this.isConnected;
		Lt(this, i && r ? E.skellyToast(r, e) : e, t, n);
	}
};
O([C({ attribute: !1 })], $.prototype, "hass", void 0), O([C({ attribute: !1 })], $.prototype, "device", void 0), O([C({
	type: Boolean,
	reflect: !0
})], $.prototype, "narrow", void 0), O([C({ type: Boolean })], $.prototype, "compact", void 0), O([C({ type: Boolean })], $.prototype, "details", void 0), O([C({ type: Boolean })], $.prototype, "liveOpen", void 0), O([C({ type: Boolean })], $.prototype, "named", void 0), O([C({ attribute: !1 })], $.prototype, "sendingTo", void 0), O([C({ attribute: !1 })], $.prototype, "onSending", void 0), O([w()], $.prototype, "_editing", void 0), O([w()], $.prototype, "_busy", void 0), O([w()], $.prototype, "_refreshing", void 0), O([w()], $.prototype, "_cancelling", void 0), O([w()], $.prototype, "_formatting", void 0), O([w()], $.prototype, "_order", void 0), O([w()], $.prototype, "_orderSaving", void 0), O([w()], $.prototype, "_sending", void 0), O([w()], $.prototype, "_highlight", void 0);
// src/panel/skelly-ultra-panel.ts
var Ro = "device", zo = 600, Bo = "skelly_ultra.panel.details";
function Vo() {
	try {
		return localStorage.getItem(Bo) === "1";
	} catch {
		return !1;
	}
}
var Ho = "skelly_ultra.panel.live_open";
function Uo() {
	try {
		let e = JSON.parse(localStorage.getItem(Ho) ?? "[]");
		return new Set(Array.isArray(e) ? e.filter((e) => typeof e == "string") : []);
	} catch {
		return /* @__PURE__ */ new Set();
	}
}
var Wo = (e) => e.device_id ?? e.entry_id, Go = "skelly_ultra.panel.skellies";
function Ko() {
	let e = new URLSearchParams(window.location.search).getAll(Ro);
	if (e.length) return new Set(e);
	try {
		let e = JSON.parse(localStorage.getItem(Go) ?? "null");
		if (Array.isArray(e) && e.length && e.every((e) => typeof e == "string")) return new Set(e);
	} catch {}
}
var qo = class extends S {
	constructor(...e) {
		super(...e), this.narrow = !1, this._compact = !1, this._details = Vo(), this._liveOpen = Uo(), this._loadingDevices = !1, this._devicesAttempted = !1, this._devicesRetries = 0, this._onSending = (e, t) => {
			t ? this._sendingTo = e : this._sendingTo === e && (this._sendingTo = void 0);
		};
	}
	connectedCallback() {
		super.connectedCallback(), this._selected = Ko(), typeof ResizeObserver < "u" && (this._resizeObserver = new ResizeObserver((e) => {
			let t = e[0]?.contentRect.width ?? 0;
			t > 0 && (this._compact = t < zo);
		}), this._resizeObserver.observe(this)), this.hass && !this._devices?.length && !this._loadingDevices && this._loadDevices();
	}
	disconnectedCallback() {
		super.disconnectedCallback(), this._resizeObserver?.disconnect(), this._resizeObserver = void 0, clearTimeout(this._devicesRetryTimer), this._devicesRetryTimer = void 0;
	}
	willUpdate(e) {
		e.has("hass") && this.hass && !this._devicesAttempted && this._loadDevices();
	}
	async _loadDevices() {
		if (this.hass) {
			clearTimeout(this._devicesRetryTimer), this._devicesRetryTimer = void 0, this._devicesAttempted = !0, this._loadingDevices = !0;
			try {
				this._devices = await lt(this.hass), this._devicesError = void 0;
			} catch (e) {
				this._devicesError = T(e);
			} finally {
				this._loadingDevices = !1;
			}
			if (this._devices?.length && !this._devicesError) this._devicesRetries = 0;
			else if (this.isConnected) {
				let e = mt[Math.min(this._devicesRetries, mt.length - 1)];
				this._devicesRetries++, this._devicesRetryTimer = setTimeout(() => this._loadDevices(), e * 1e3);
			}
		}
	}
	get _shown() {
		let e = this._devices ?? [], t = this._selected;
		if (!t) return e;
		let n = e.filter((e) => t.has(e.entry_id) || e.device_id !== null && t.has(e.device_id));
		return n.length || !t.size ? n : e;
	}
	_onAllChange(e) {
		let t = e.target.checked;
		this._select(t ? void 0 : /* @__PURE__ */ new Set());
	}
	_onDeviceToggle(e, t) {
		let n = t.target.checked, r = new Set(this._shown.map(Wo));
		n ? r.add(Wo(e)) : r.delete(Wo(e));
		let i = (this._devices ?? []).every((e) => r.has(Wo(e)));
		this._select(i ? void 0 : r);
	}
	_select(e) {
		this._selected = e;
		let t = [...e ?? []], n = new URL(window.location.href);
		n.searchParams.delete(Ro);
		for (let e of t) n.searchParams.append(Ro, e);
		history.replaceState(history.state, "", n);
		try {
			t.length ? localStorage.setItem(Go, JSON.stringify(t)) : localStorage.removeItem(Go);
		} catch {}
	}
	_onDetails(e) {
		this._details = e.detail.details;
		try {
			localStorage.setItem(Bo, this._details ? "1" : "0");
		} catch {}
	}
	_onLiveOpen(e, t) {
		let n = new Set(this._liveOpen);
		t.detail.open ? n.add(Wo(e)) : n.delete(Wo(e)), this._liveOpen = n;
		try {
			n.size ? localStorage.setItem(Ho, JSON.stringify([...n])) : localStorage.removeItem(Ho);
		} catch {}
	}
	static {
		this.styles = [D, o`
			:host {
				display: block;
				min-height: 100%;
				background-color: var(--primary-background-color);
			}

			.toolbar {
				display: flex;
				align-items: center;
				gap: 8px;
				box-sizing: border-box;
				height: var(--header-height, 56px);
				padding: 0 16px;
				background-color: var(--app-header-background-color, var(--primary-color));
				color: var(--app-header-text-color, var(--text-primary-color, #fff));
				border-bottom: var(--app-header-border-bottom, none);
				font-size: 20px;
			}

			:host([narrow]) .toolbar {
				padding-left: 4px;
			}

			.title {
				flex: 1;
			}

			.content {
				display: flex;
				flex-direction: column;
				gap: 16px;
				padding: 16px;
			}

			ha-card {
				padding: 8px 16px 16px;
			}

			:host([narrow]) .content {
				gap: 8px;
				padding: 8px;
			}

			:host([narrow]) ha-card {
				padding: 8px 12px 12px;
			}

			.picker {
				display: flex;
				flex-wrap: wrap;
				align-items: center;
				gap: 8px;
			}

			.picker label {
				display: inline-flex;
				align-items: center;
				gap: 4px;
				box-sizing: border-box;
				min-height: 32px;
				padding: 4px 12px 4px 8px;
				border: 1px solid var(--divider-color);
				border-radius: 16px;
				background: var(--card-background-color);
				font-size: 14px;
				cursor: pointer;
			}

			.picker label.checked {
				border-color: var(--primary-color);
			}

			.picker input {
				margin: 0;
				accent-color: var(--primary-color);
			}

			.error {
				color: var(--error-color, #db4437);
			}
		`];
	}
	render() {
		return b`
			<div class="toolbar">
				${this.narrow ? b`<ha-icon-button
								.label=${E.openSidebar}
								@click=${this._toggleSidebar}
							>
								<ha-icon icon="mdi:menu"></ha-icon>
							</ha-icon-button>` : x}
				<div class="title">${E.panelTitle}</div>
			</div>
			<div class="content">${this._renderContent()}</div>
		`;
	}
	_renderContent() {
		if (this._devicesError) return b`<ha-card>
				<p class="error">${E.devicesFailed(this._devicesError)}</p>
			</ha-card>`;
		if (!this._devices) return b`<ha-card>
				<p class="secondary">${E.loadingDevices}</p>
			</ha-card>`;
		if (!this._devices.length) return b`<ha-card><p>${E.noDevices}</p></ha-card>`;
		let e = this._shown;
		return b`
			${this._devices.length > 1 ? this._renderPicker(this._devices, e) : x}
			${e.length ? Tr(e, (e) => e.entry_id, (t) => b`<sk-skelly-files
								.hass=${this.hass}
								.device=${t}
								?narrow=${this.narrow}
								?compact=${this._compact}
								?details=${this._details}
								.liveOpen=${this._liveOpen.has(Wo(t))}
								?named=${e.length > 1}
								.sendingTo=${this._sendingTo}
								.onSending=${this._onSending}
								@sk-details=${this._onDetails}
								@sk-live-open=${(e) => this._onLiveOpen(t, e)}
							></sk-skelly-files>`) : b`<ha-card>
							<p class="secondary none">${E.noneChosen}</p>
						</ha-card>`}
		`;
	}
	_renderPicker(e, t) {
		let n = t.length === e.length;
		return b`<div
			class="picker"
			role="group"
			aria-label=${E.skelliesShown}
		>
			<label class=${n ? "all checked" : "all"}>
				<input
					type="checkbox"
					.checked=${k(n)}
					.indeterminate=${k(!n && t.length > 0)}
					@change=${this._onAllChange}
				/>
				${E.allSkellies}
			</label>
			${e.map((e) => {
			let n = t.includes(e);
			return b`<label
					class=${n ? "checked" : ""}
					data-entry-id=${e.entry_id}
				>
					<input
						type="checkbox"
						.checked=${k(n)}
						@change=${(t) => this._onDeviceToggle(e, t)}
					/>
					${e.name}
				</label>`;
		})}
		</div>`;
	}
	_toggleSidebar() {
		this.dispatchEvent(new CustomEvent("hass-toggle-menu", {
			bubbles: !0,
			composed: !0
		}));
	}
};
O([C({ attribute: !1 })], qo.prototype, "hass", void 0), O([C({
	type: Boolean,
	reflect: !0
})], qo.prototype, "narrow", void 0), O([C({ attribute: !1 })], qo.prototype, "panel", void 0), O([w()], qo.prototype, "_devices", void 0), O([w()], qo.prototype, "_devicesError", void 0), O([w()], qo.prototype, "_selected", void 0), O([w()], qo.prototype, "_compact", void 0), O([w()], qo.prototype, "_details", void 0), O([w()], qo.prototype, "_liveOpen", void 0), O([w()], qo.prototype, "_sendingTo", void 0);
// src/main.ts
var Jo = [
	[Tt, X],
	[Et, to],
	[Dt, Mo],
	[Ot, ur],
	[kt, j],
	[jt, eo],
	[Mt, po],
	[Nt, Q],
	[At, A],
	[Ft, $a],
	[Pt, $],
	[xt, qo],
	[Ct, Gt],
	[wt, Zt]
];
function Yo() {
	for (let [e, t] of Jo) customElements.get(e) || customElements.define(e, t);
	window.customCards = window.customCards ?? [], window.customCards.some((e) => e.type === "skelly-ultra-card") || window.customCards.push(Kt);
}
function Xo(e = window.customElements) {
	return e.whenDefined("home-assistant").then(() => {
		window.customElements !== e && Yo();
	});
}
Yo(), Xo();
export { Yo as register, Xo as registerAgainAfterHaBoots };
