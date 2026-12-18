// Homepage-only progressive enhancement. Procedural geometry, no downloaded textures.
function architecturalScene(T, compact) {
    const scene = new T.Scene();
    scene.background = new T.Color(0x081426);
    scene.add(new T.HemisphereLight(0xe2ecff, 0xc19473, 1.35));
    const sun = new T.DirectionalLight(0xffd3a3, 3.85);
    sun.position.set(-12, 9, 10);
    // One cached map for the fixed architecture and trees. The ripples do not cast.
    sun.castShadow = true;
    const shadowSize = compact ? 512 : 1024;
    sun.shadow.mapSize.set(shadowSize, shadowSize);
    Object.assign(sun.shadow.camera, {left:-11, right:11, bottom:-9, top:10, near:1, far:34});
    sun.shadow.camera.updateProjectionMatrix();
    sun.shadow.normalBias = .022;
    sun.shadow.bias = -.00023;
    sun.shadow.radius = 2;
    scene.add(sun);
    const fill = new T.DirectionalLight(0xc1d7f1, 1.08);
    fill.position.set(7, 5, -8);
    scene.add(fill);

    const materials = {
        base: 0x403830, earth: 0x6a5b42, paving: 0xb8a28d, coping: 0xc9aa8d,
        stone: 0xc9b5a0, stoneShade: 0xa18d7d, fascia: 0x66554b, timber: 0xa96742,
        timberDark: 0x6b4633, black: 0x2d2825, copper: 0xbc7e51, furnishing: 0x9b7962,
        cushion: 0xe0b9a0, lawn: 0x616b42, leaf: 0x536a3c, leafLight: 0x778551,
        pool: 0x23565d, ripple: 0x648b88, shade: 0x756457, ceiling: 0xeee0bc,
    };
    const glass = new T.MeshStandardMaterial({
        color: 0x496774, emissive: 0xe19a55, emissiveIntensity: .085,
        roughness: .12, transparent: true, opacity: .36, depthWrite: false
    });
    const stage = new T.Group();
    scene.add(stage);
    const batches = new Map();
    const geometries = {
        box: new T.BoxGeometry(), leaf: new T.IcosahedronGeometry(.5, 1),
        round: new T.CylinderGeometry(.5, .5, 1, 10), branch: new T.CylinderGeometry(.25, .5, 1, 6),
    };
    function part(key, x, y, z, w, h, d, rotation = 0, shape = "box") {
        const id = `${key}:${shape}`;
        if (!batches.has(id)) batches.set(id, {key, shape, objects:[]});
        batches.get(id).objects.push([x, y, z, w, h, d, rotation]);
    }
    function pane(x, y, z, w, h, d, rotation = 0) {
        const surface = new T.Mesh(geometries.box, glass);
        surface.position.set(x, y, z);
        surface.scale.set(w, h, d);
        surface.rotation.y = rotation;
        stage.add(surface);
    }

    // Model-board terrain, stone terrace, lawn, reflecting pool and individually paved walk.
    part("base", 0, -.64, 0, 17.6, .8, 12.2);
    part("earth", 0, -.19, 0, 17.5, .12, 12.1);
    part("lawn", -6.9, -.10, 0, 3.2, .08, 11.8);
    part("lawn", 7.15, -.10, -.15, 2.6, .08, 11.5);
    part("paving", .15, -.087, 2.15, 12.0, .14, 6.7);
    part("shade", .0, -.003, .05, 11.9, .045, 3.55);
    for (let cell = 0; cell < 9; cell++) {
        part("coping", -6.85 + cell * .74, -.045, 5.56, .65, .07, .52);
    }
    part("coping", 2.33, .018, 3.66, 6.35, .12, 3.0);
    part("pool", 2.33, .087, 3.66, 6.06, .055, 2.70);
    for (let mark = 0; mark < 28; mark++) {
        const z = 2.58 + (mark % 7) * .344;
        const x = .12 + (mark * .77) % 4.61;
        part("ripple", x, .118, z, .2 + mark % 3 * .18, .006, .022, .025 * (mark % 3));
    }
    for (let i = 0; i < 7; i++) part("timber", 5.7 + i * .15, -.01, 3.6, .12, .055, 3);
    part("paving", -1.55, .07, 1.72, 4.95, .15, .35);
    part("coping", -1.55, .135, 1.54, 4.95, .11, .37);

    // Ground floor: stone service wing, recessed entry, and copper-framed living room.
    part("stoneShade", -.2, .16, -1.25, 11.7, .36, 5.45);
    part("stone", -4.45, 1.65, -1.28, 3.10, 3.0, 5.30);
    part("fascia", 1.6, 1.68, -3.75, 8.94, 3.06, .20);
    part("stoneShade", 6.05, 1.65, -2.30, .28, 3.0, 2.9);
    for (let line = 0; line < 13; line++) {
        part("stoneShade", -4.45, .4 + line * .213, 1.377, 3.09, .013, .013);
        part("stoneShade", -6.004, .4 + line * .213, -1.28, .012, .013, 5.27);
    }
    part("timberDark", -2.35, 1.56, .74, 1.11, 2.5, .12);
    part("copper", -1.98, 1.50, .821, .027, .58, .04);
    for (const x of [-5.36,-3.47]) {
        part("black", x, 1.76, 1.41, .16, .59, .11);
        part("ceiling", x, 1.76, 1.48, .088, .47, .055);
    }
    for (const x of [-1.69, 1.72, 3.06, 4.41]) {
        part("black", x, 2.65, .18, .02, .65, .02);
        part("ceiling", x, 2.33, .18, .26, .17, .26, 0, "round");
    }
    // Furniture forms visible through the glazing.
    part("timber", 2.1, .35, -.68, 3.75, .09, 1.74);
    part("furnishing", 3.28, .61, -.29, 2.33, .36, .83);
    part("cushion", 3.28, .98, -.65, 2.33, .61, .22);
    for (const x of [2.30, 3.26, 4.18]) part("cushion", x, .82, -.24, .85, .20, .76);
    part("timberDark", 1.1, .70, .24, .88, .10, .72);
    part("timberDark", 1.1, .53, .24, .09, .34, .09, .0, "round");
    part("ceiling", 2.63, 2.77, -.31, 2.32, .035, .07);
    // Warm recesses behind the glass share the existing emissive batch.
    for (const x of [.7, 2.65, 4.6]) part("ceiling", x, 1.69, -3.63, .055, 2.27, .035);
    part("ceiling", 2.1, 4.91, -3.98, 3.84, .06, .04);
    for (const x of [-1.47, -.11, 1.25, 2.61, 3.97, 5.33, 6.05]) {
        part("black", x, 1.69, 1.37, .075, 2.77, .115);
    }
    for (const y of [.34, 2.99]) part("black", 2.27, y, 1.38, 7.57, .09, .12);
    pane(2.26, 1.66, 1.37, 7.42, 2.59, .02);
    pane(6.05, 1.66, -.25, .02, 2.59, 3.10);
    for (const z of [1.40, .16, -1.15, -1.81]) part("black", 6.055, 1.67, z, .10, 2.77, .08);
    part("fascia", -.05, 3.22, -1.14, 12.50, .35, 6.01);
    part("timber", .42, 3.02, .19, 10.7, .055, 2.73);
    part("stone", -.08, 3.41, -1.15, 12.55, .075, 6.06);

    // Cantilevered upper floor, bronze sun screen, window bands and deep roof overhang.
    part("stone", -1.80, 4.64, -2.25, 4.85, 2.48, 3.84);
    part("stoneShade", 2.14, 4.64, -4.14, 4.31, 2.48, .28);
    part("timberDark", 4.18, 4.59, -2.08, .29, 2.42, 4.10);
    for (let i = 0; i < 17; i++) {
        part("timber", 4.34, 4.64, -3.98 + i * .233, .12, 2.40, .075, -.25);
    }
    part("timber", 1.82, 3.51, -.26, 4.73, .12, 1.15);
    part("black", 2.32, 3.98, .27, 3.68, .064, .07);
    for (const x of [.56, 1.47, 2.38, 3.29, 4.19]) {
        part("black", x, 4.64, -.30, .072, 2.50, .08);
        part("black", x, 3.73, .26, .045, .50, .049);
    }
    pane(2.40, 4.66, -.303, 3.58, 2.36, .02);
    pane(2.37, 3.74, .257, 3.58, .42, .02);
    part("furnishing", 2.45, 3.68, -.80, 1.42, .22, .76);
    part("ceiling", 2.25, 5.82, -.79, 1.85, .035, .09);
    part("fascia", -1.88, 4.66, -.30, 4.76, 2.40, .08);
    part("fascia", -.11, 5.98, -1.87, 9.02, .26, 5.05);
    part("stone", -.11, 6.133, -1.87, 9.04, .056, 5.09);
    part("timber", -.13, 5.823, -.26, 8.90, .052, 1.79);
    // Recessed skylights, parapet and warm light beneath the eaves.
    part("stoneShade", -.11, 6.17, -1.87, 8.65, .018, 4.72);
    for (const z of [-4.36,.62]) part("stone", -.11, 6.20, z, 9.04, .13, .079);
    for (const x of [-4.59,4.37]) part("stone", x, 6.20, -1.87, .078, .13, 5.07);
    for (let i = 0; i < 5; i++) part("black", -2.9 + i * .74, 6.22, -2.63, .68, .09, 1.24);
    for (const z of [-3.3,-1.96]) part("fascia", -1.42, 6.235, z, 3.74, .12, .10);
    part("ceiling", -.10, 5.79, .51, 8.8, .033, .065);
    part("ceiling", .43, 3.008, 1.66, 10.54, .035, .067);
    part("stone", -2.06, 3.61, 1.39, 4.4, .31, .56);
    for (let i = 0; i < 11; i++) {
        part(i % 3 ? "leaf" : "leafLight", -4 + i * .389, 3.83, 1.4, .50, .33 + .08 * (i % 3), .42, i, "leaf");
    }

    // Pergola and side boundary, with real gaps between beams.
    for (const x of [-5.74, -2.92]) {
        part("timberDark", x, 1.58, 2.48, .15, 3.14, .15);
        part("timber", x, 3.13, 1.68, .16, .18, 1.72);
    }
    for (let beam = 0; beam < 8; beam++) {
        part("timber", -5.72 + beam * .402, 3.25, 1.70, .095, .088, 1.78);
    }
    part("stoneShade", 7.71, .31, -2.69, .32, .69, 4.15);
    for (let fence = 0; fence < 14; fence++) {
        part("timberDark", 7.71, .79, -4.64 + fence * .3, .127, .48, .105);
    }

    // Multi-scale grouped foliage, copper-toned planters, and poolside furniture.
    for (const [x,z,height] of [[-7.2, -2.6, 3.1], [-7.0, 2.90, 2.35], [7.04, -2.4, 2.80], [7.20, 3.1, 1.8]]) {
        part("timberDark", x, height * .42, z, .21, height * .84, .20, 0, "branch");
        for (let crown = 0; crown < 7; crown++) {
            const angle = crown * 2.4;
            part(crown % 2 ? "leaf" : "leafLight",
                x + Math.cos(angle) * .59, height * (.78 + crown * .035), z + Math.sin(angle) * .55,
                .91 + (crown % 2) * .21, .92, 1.06, angle, "leaf");
        }
    }
    for (let shrub = 0; shrub < 15; shrub++) {
        const x = (shrub < 8 ? -8.03 : 7.85) + .11 * Math.sin(shrub);
        const z = -4.65 + (shrub % 8) * 1.17;
        part("leaf", x, .23, z, .54, .5, .57, shrub, "leaf");
        part("leafLight", x + .12, .37, z - .09, .4, .39, .48, shrub, "leaf");
    }
    for (const x of [-2.52, -1.55]) {
        part("timberDark", x, .08, 3.42, .72, .2, 1.7);
        part("cushion", x, .23, 3.40, .68, .10, 1.62);
        part("furnishing", x, .34, 3.94, .62, .14, .4);
    }
    for (const x of [-2.92, 6.44]) {
        part("copper", x, .15, 1.83, .49, .43, .49, 0, "round");
        part("leafLight", x, .53, 1.83, .64, .59, .64, 0, "leaf");
    }

    const transform = new T.Object3D();
    const surfaces = new Map();
    const roughness = {pool:.22, ripple:.38, copper:.31, timber:.53, timberDark:.58, stone:.88};
    let ripples;
    for (const {key, shape, objects} of batches.values()) {
        if (!surfaces.has(key)) {
            surfaces.set(key, new T.MeshStandardMaterial({
                color: materials[key], roughness: roughness[key] ?? .76,
                metalness: key === "copper" ? .46 : 0,
                emissive: key === "ceiling" ? 0xf3bd68 : 0,
                emissiveIntensity: key === "ceiling" ? 2.2 : 0,
            }));
        }
        const batch = new T.InstancedMesh(geometries[shape], surfaces.get(key), objects.length);
        batch.castShadow = key !== "ripple" && key !== "ceiling";
        batch.receiveShadow = key !== "ceiling";
        if (key === "ripple") ripples = batch;
        objects.forEach(([x,y,z,w,h,d,angle], index) => {
            transform.position.set(x,y,z);
            transform.scale.set(w,h,d);
            transform.rotation.y = angle;
            transform.updateMatrix();
            batch.setMatrixAt(index, transform.matrix);
        });
        stage.add(batch);
    }
    // The sun screen pivots on individual axes in one instanced draw. Only the
    // fixed envelope casts shadows, so no new depth pass is needed for motion.
    const screen = new T.InstancedMesh(geometries.box, surfaces.get("timber"), 22);
    screen.receiveShadow = true;
    stage.add(screen);
    let previousPhase;
    return {
        scene,
        setPhase(phase) {
            if (phase === previousPhase) return;
            previousPhase = phase;
            ripples.position.x = phase * .23;
            ripples.position.z = phase * .13;
            transform.scale.set(.062, 2.40, .204);
            transform.rotation.y = -.42 + phase * .88;
            for (let index = 0; index < screen.count; index++) {
                transform.position.set(-4.23 + index * .223, 4.66, -.144);
                transform.updateMatrix();
                screen.setMatrixAt(index, transform.matrix);
            }
            screen.instanceMatrix.needsUpdate = true;
        },
        dispose() {
            sun.shadow.dispose();
            stage.traverse(object => { if (object.isInstancedMesh) object.dispose(); });
            Object.values(geometries).forEach(geometry => geometry.dispose());
            surfaces.forEach(material => material.dispose());
            glass.dispose();
            scene.clear();
        },
    };
}

const tour = document.querySelector("#villa-tour");
if (tour) setupTour(tour);

function setupTour(root) {
    const dialog = root.querySelector("dialog");
    if (!dialog.showModal) return;
    const start = root.querySelector("[data-architecture-load]");
    const exit = root.querySelector("[data-architecture-stop]");
    const stage = dialog.querySelector("[data-architecture-view]");
    const drawing = stage.querySelector("[data-architecture-poster]");
    const controls = dialog.querySelector("[data-architecture-controls]");
    const status = dialog.querySelector("[data-architecture-status]");
    const retry = dialog.querySelector("[data-retry]");
    const pan = controls.querySelector("[data-pan]");
    const viewpoints = dialog.querySelectorAll("[data-view]");
    const hotspots = stage.querySelectorAll("[data-hotspot]");
    const description = dialog.querySelector("#tour-description");
    let attempt = 0;
    let active;

    function release() {
        attempt++;
        active?.dispose();
        active = undefined;
        drawing.hidden = false;
        hotspots.forEach(button => button.hidden = true);
        retry.hidden = controls.hidden = true;
        pan.setAttribute("aria-pressed","false");
        status.textContent = "";
        root.dataset.architectureState = "poster";
    }

    function select(view) {
        dialog.dataset.view = view;
        for (const button of viewpoints) {
            const current = button.dataset.view === view;
            button.setAttribute("aria-pressed", String(current));
            if (current) description.textContent = button.dataset.description;
        }
        active?.setView(view);
    }

    async function load() {
        if (root.dataset.architectureState === "loading" || active) return;
        if (!dialog.open) {
            select("overview");
            dialog.showModal();
            dialog.scrollTop = 0;
        }
        const token = ++attempt;
        root.dataset.architectureState = "loading";
        retry.hidden = true;
        status.textContent = status.dataset.loading;
        const canvas = document.createElement("canvas");
        canvas.tabIndex = 0;
        canvas.setAttribute("aria-label", controls.firstElementChild.getAttribute("aria-label"));
        canvas.setAttribute("aria-describedby", "tour-description tour-help");
        const fail = () => {
            if (token !== attempt) return;
            const refocus = document.activeElement === canvas || controls.contains(document.activeElement);
            release();
            root.dataset.architectureState = "fallback";
            status.textContent = status.dataset.failure;
            retry.hidden = false;
            if (refocus) retry.focus();
        };
        let gl;
        const started = performance.now();
        try {
            gl = canvas.getContext("webgl2", {antialias:true, powerPreference:"low-power", alpha:false});
            if (!gl) return fail();
            const T = await import("../vendor/three-r187/three.module.js");
            if (!dialog.open || token !== attempt) {
                gl.getExtension("WEBGL_lose_context")?.loseContext();
                return;
            }
            const renderer = new T.WebGLRenderer({canvas, context:gl, antialias:true});
            try {
                active = manualView(T, renderer, root, stage, pan, fail, started);
            } catch (error) {
                renderer.dispose();
                throw error;
            }
            active.firstFrame(dialog.dataset.view);
            stage.prepend(canvas);
            drawing.hidden = true;
            controls.hidden = false;
            status.textContent = "";
            root.dataset.architectureState = "ready";
            if ([exit, dialog, document.body].includes(document.activeElement)) canvas.focus({preventScroll:true});
        } catch {
            if (!active) gl?.getExtension("WEBGL_lose_context")?.loseContext();
            fail();
        }
    }

    start.hidden = false;
    start.addEventListener("click", load);
    retry.addEventListener("click", load);
    exit.addEventListener("click", () => dialog.close());
    dialog.addEventListener("close", () => {
        if (dialog.open) return;
        release();
        start.focus({preventScroll:true});
    });
    window.addEventListener("pagehide", () => {
        if (dialog.open) dialog.close();
        release();
    });
    for (const button of viewpoints) button.addEventListener("click", () => select(button.dataset.view));
    for (const button of hotspots) button.addEventListener("click", () => {
        select(button.dataset.hotspot);
        stage.querySelector("canvas")?.focus({preventScroll:true});
    });
    pan.addEventListener("click", () => pan.setAttribute("aria-pressed", String(pan.getAttribute("aria-pressed") !== "true")));
    controls.addEventListener("click", event => {
        const button = event.target.closest("button");
        if (button?.hasAttribute("data-architecture-reset")) {
            pan.setAttribute("aria-pressed","false");
            select("overview");
        } else if (button?.dataset.architectureOrbit) active?.move(button.dataset.architectureOrbit);
    });
    stage.addEventListener("keydown", event => {
        if (!active || event.target.tagName !== "CANVAS" || event.ctrlKey || event.metaKey || event.altKey) return;
        const action = {ArrowLeft:"left", ArrowRight:"right", ArrowUp:"up", ArrowDown:"down",
            "+":"in", "=":"in", "-":"out", Home:"reset"}[event.key];
        if (!action) return;
        event.preventDefault();
        if (action === "reset") controls.querySelector("[data-architecture-reset]").click();
        else active.move(action, event.shiftKey);
    });
}

function checkFrame(gl) {
    // Sample one scanline once, synchronously. No readback during interaction.
    const line = new Uint8Array(gl.drawingBufferWidth * 4);
    gl.readPixels(0, Math.floor(gl.drawingBufferHeight / 2), gl.drawingBufferWidth, 1,
        gl.RGBA, gl.UNSIGNED_BYTE, line);
    let contrast = 0;
    for (let i = 4; i < line.length; i += 4) {
        if (Math.abs(line[i] - line[0]) > 22) contrast++;
    }
    if (gl.isContextLost() || contrast < gl.drawingBufferWidth * .05) throw Error("Empty 3D frame");
}

function manualView(T, renderer, root, stage, pan, fail, started) {
    const compact = navigator.deviceMemory <= 4 || Math.min(innerWidth, innerHeight) <= 540;
    const model = architecturalScene(T, compact);
    const canvas = renderer.domElement;
    const camera = new T.PerspectiveCamera(37, 1, .1, 160);
    renderer.toneMapping = T.ACESFilmicToneMapping;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.autoUpdate = false;
    renderer.shadowMap.needsUpdate = true;
    model.setPhase(.3);
    const views = {
        overview: {yaw:.56, tilt:.41, radius:27, x:0, y:1, z:0},
        entrance: {yaw:.16, tilt:.13, radius:10, x:-2.25, y:1.7, z:.76},
        balcony: {yaw:-.35, tilt:.17, radius:10, x:.96, y:4.3, z:.16},
        pool: {yaw:.62, tilt:.57, radius:12, x:1.0, y:.55, z:3.4},
    };
    const target = new T.Vector3();
    const markers = [...stage.querySelectorAll("[data-hotspot]")];
    let overview = true;
    const clamp = T.MathUtils.clamp;
    const pointers = new Map();
    const controller = new AbortController();
    const options = {signal:controller.signal};
    let pose;
    let frame = 0;
    let count = 0;
    let cpu = 0;
    let visible = true;
    let size;

    function render() {
        const width = stage.clientWidth;
        const height = stage.clientHeight;
        if (!width || !height) throw Error("Empty viewport");
        const begin = performance.now();
        const resolution = width + "x" + height;
        if (size !== resolution) {
            size = resolution;
            const budget = compact ? 1200000 : 2400000;
            renderer.setPixelRatio(Math.min(devicePixelRatio, compact ? 1 : 1.4, Math.sqrt(budget / (width * height))));
            renderer.setSize(width, height, false);
            camera.aspect = width / height;
            camera.updateProjectionMatrix();
        }
        const {yaw, tilt, radius, x, y, z} = pose;
        const distance = radius * Math.max(1, 1.28 / camera.aspect);
        camera.position.set(x + distance * Math.sin(yaw) * Math.cos(tilt),
                            y + distance * Math.sin(tilt),
                            z + distance * Math.cos(yaw) * Math.cos(tilt));
        target.set(x,y,z);
        camera.lookAt(target);
        renderer.render(model.scene, camera);
        // The labelled presets remain available when the camera leaves the overview.
        for (const button of markers) {
            button.hidden = !overview;
            if (!overview) continue;
            const point = views[button.dataset.hotspot];
            target.set(point.x,point.y,point.z).project(camera);
            button.style.left = (target.x + 1) * 50 + "%";
            button.style.top = (1 - target.y) * 50 + "%";
        }
        if (!count) {
            checkFrame(renderer.getContext());
            root.dataset.architectureInitMs = (performance.now() - started).toFixed(1);
        }
        count++;
        cpu += performance.now() - begin;
        root.dataset.architectureMetrics = JSON.stringify({
            frames:count, cpuDrawMs:Number((cpu/count).toFixed(2)), moving:false, ...pose,
            drawCalls:renderer.info.render.calls, triangles:renderer.info.render.triangles,
            geometries:renderer.info.memory.geometries, textures:renderer.info.memory.textures,
            pixelRatio:renderer.getPixelRatio(),
        });
    }
    function refresh() {
        if (frame || !visible || document.hidden || controller.signal.aborted) return;
        frame = requestAnimationFrame(() => {
            frame = 0;
            if (!visible || document.hidden || !stage.closest("dialog").open) return;
            try { render(); } catch { fail(); }
        });
    }
    function updateVisibility() {
        if (visible && !document.hidden) refresh();
        else {
            cancelAnimationFrame(frame);
            frame = 0;
            pointers.clear();
        }
    }
    const intersection = new IntersectionObserver(entries => {
        visible = entries.at(-1).isIntersecting;
        updateVisibility();
    });
    intersection.observe(stage);
    const resize = new ResizeObserver(refresh);
    resize.observe(stage);
    document.addEventListener("visibilitychange", updateVisibility, options);
    canvas.addEventListener("webglcontextlost", fail, options);

    function zoom(factor) {
        overview = false;
        pose.radius = clamp(pose.radius * factor, 7.5, 46);
        refresh();
    }
    function shift(dx, dy, forcePan) {
        overview = false;
        if (forcePan || pan.getAttribute("aria-pressed") === "true") {
            const scale = pose.radius * Math.max(1, 1.28 / camera.aspect) * .67 / stage.clientHeight;
            pose.x = clamp(pose.x - dx * scale * Math.cos(pose.yaw), -7, 7);
            pose.z = clamp(pose.z + dx * scale * Math.sin(pose.yaw), -4, 4);
            pose.y = clamp(pose.y + dy * scale, 0, 6.5);
        } else {
            pose.yaw -= dx * .007;
            pose.tilt = clamp(pose.tilt + dy * .006, .08, 1.25);
        }
        refresh();
    }
    canvas.addEventListener("pointerdown", event => {
        if (event.button !== 0 || pointers.size >= 2) return;
        canvas.setPointerCapture(event.pointerId);
        pointers.set(event.pointerId, event);
    }, options);
    canvas.addEventListener("pointermove", event => {
        const old = pointers.get(event.pointerId);
        if (!old) return;
        pointers.set(event.pointerId, event);
        const dx = event.clientX - old.clientX;
        const dy = event.clientY - old.clientY;
        if (pointers.size === 1) return shift(dx,dy,event.shiftKey);
        const other = [...pointers.values()].find(point => point !== event);
        const gap = point => Math.max(1, Math.hypot(point.clientX-other.clientX, point.clientY-other.clientY));
        zoom(gap(old) / gap(event));
        shift(dx/2,dy/2,true);
    }, options);
    for (const type of ["pointerup","pointercancel","lostpointercapture"]) {
        canvas.addEventListener(type, event => pointers.delete(event.pointerId), options);
    }
    canvas.addEventListener("wheel", event => {
        if (event.ctrlKey || event.metaKey || !event.deltaY) return;
        event.preventDefault();
        zoom(event.deltaY < 0 ? .91 : 1/.91);
    }, {...options, passive:false});

    return {
        firstFrame(view) { overview = view === "overview"; pose = {...views[view]}; render(); },
        setView(view) { overview = view === "overview"; pose = {...views[view]}; refresh(); },
        move(action, forcePan) {
            if (action === "in" || action === "out") return zoom(action === "in" ? .85 : 1/.85);
            const [dx,dy] = {left:[28,0], right:[-28,0], up:[0,20], down:[0,-20]}[action];
            shift(dx,dy,forcePan);
        },
        dispose() {
            cancelAnimationFrame(frame);
            controller.abort();
            intersection.disconnect();
            resize.disconnect();
            model.dispose();
            renderer.dispose();
            if (!renderer.getContext().isContextLost()) renderer.forceContextLoss();
            canvas.remove();
            delete root.dataset.architectureMetrics;
            delete root.dataset.architectureInitMs;
        },
    };
}
