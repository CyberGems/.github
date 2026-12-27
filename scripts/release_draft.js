// Each rule describes one user outcome. Keep unknown subjects in the audit
// until an editor can verify the effect and write both versions.
const outcomes = [
  ['improvement', /(?:sync official png icon across|refresh .*app and installer icons)/i,
    'The app and installer use matching icons.',
    'La aplicación y el instalador muestran el mismo icono.'],
  ['improvement', /(?:make .*tray icons sober|make .*tray icons simpler)/i,
    'Tray icons have a simpler design.',
    'Los iconos de la bandeja tienen un diseño más sencillo.'],
  ['improvement', /(?:tray: .*brand header|normalize tray header|center tray branding|tray header branding)/i,
    'The tray menu has a revised header.',
    'El menú de la bandeja tiene una cabecera renovada.'],
  ['improvement', /(?:tray: .*fallback for missing .*icons|tray: .*fallback .*catalog .*fallback)/i,
    'A fallback icon identifies other apps in the tray menu when their images are unavailable.',
    'El menú de la bandeja muestra un icono alternativo cuando no se encuentra la imagen de otra aplicación.'],
  ['fix', /(?:anchor the tray pin tip to the tray display|tray pin tip.*correct monitor)/i,
    'The pinning guide opens on the display that contains the system tray.',
    'La guía para fijar el icono se abre en la pantalla donde está la bandeja del sistema.'],
  ['fix', /(?:anchor the tray menu on the cursor monitor|tray menu.*wrong monitor)/i,
    'The tray menu opens on the display where the pointer is located.',
    'El menú de la bandeja se abre en la pantalla donde está el puntero.'],
  ['improvement', /(?:convert tray pin tip from .*modal to standalone|tray pin tip.*standalone window)/i,
    'The tray icon guide opens in its own window.',
    'La guía del icono de la bandeja se abre en su propia ventana.'],
  ['improvement', /(?:tint settings saved led|settings saved .*accent)/i,
    'The save indicator in Settings follows your accent color.',
    'El indicador de guardado de Ajustes usa el color de acento elegido.'],
  ['improvement', /(?:widen the settings panel|enlarge the settings sidebar|widen .*settings sidebar)/i,
    'Settings leaves more room for the names of sections and options.',
    'Ajustes deja más espacio para los nombres de las secciones y las opciones.'],
  ['improvement', /(?:turn settings section labels into .*headings|settings section.*accessible headings)/i,
    'Screen reader users can navigate Settings by section heading.',
    'Con un lector de pantalla puedes recorrer Ajustes por títulos de sección.'],
  ['improvement', /(?:use the suite wording for the .*help label|align .*help labels)/i,
    'Translated Help commands use more consistent wording.',
    'Los comandos traducidos de Ayuda usan términos más uniformes.'],
  ['improvement', /open the more help submenu as a side flyout/i,
    'The Help submenu opens beside the main menu.',
    'El submenú de Ayuda se abre junto al menú principal.'],
  ['fix', /fix about footer website links/i,
    'The website links at the bottom of About open the correct pages.',
    'Los enlaces al pie de Acerca de abren las páginas correctas.'],
  ['improvement', /(?:toggle overflow and more menus on repeat click|close .*menu on repeated click)/i,
    'Click the same menu button again to close it.',
    'Vuelve a pulsar el botón del menú para cerrarlo.'],
  ['fix', /(?:fix maximize flicker|fix flicker on maximize)/i,
    'Maximizing the window reduces flicker during the transition.',
    'Al maximizar la ventana se reduce el parpadeo durante la transición.'],
  ['improvement', /close about on backdrop click/i,
    'You can dismiss the About window by clicking outside it.',
    'Puedes cerrar la ventana Acerca de con un clic fuera de ella.'],
  ['improvement', /(?:upgrade toolbar icons|refresh toolbar icons)/i,
    'Updated icons make toolbar actions easier to distinguish.',
    'Los iconos renovados ayudan a distinguir las acciones de la barra de herramientas.'],
  ['improvement', /(?:keep .*language chips on one line|keep .*language buttons on one row)/i,
    'The language buttons fit on a single line.',
    'Los botones de idioma caben en una sola línea.'],
  ['improvement', /(?:preview each theme card|theme previews.*settings|live theme previews)/i,
    'Theme previews in Settings show how the window will look before you choose a theme.',
    'Las vistas previas en Ajustes muestran el aspecto de la ventana antes de elegir un tema.'],
  ['improvement', /(?:shortcut recording feedback|shortcut recording.*feedback)/i,
    'Settings gives clearer feedback while you record a shortcut.',
    'Ajustes muestra indicaciones más claras mientras grabas un atajo.'],
  ['feature', /(?:open taskbar settings through|open taskbar settings from)/i,
    'You can open Windows taskbar settings from the app.',
    'Puedes abrir la configuración de la barra de tareas de Windows desde la aplicación.'],
  ['security', /(?:harden portable updates and terminal|protect portable updates)/i,
    'This release adds safeguards to the portable update process.',
    'Esta versión añade comprobaciones de seguridad al proceso de actualización portátil.'],
  ['feature', /add operation type filter and retry all/i,
    'Filter the history by operation type and retry failed jobs together.',
    'Puedes filtrar el historial por tipo de operación y reintentar las tareas fallidas en grupo.'],
  ['fix', /fix settings (?:panel )?accessibility/i,
    'Accessibility fixes make it easier to work with controls in Settings.',
    'Las correcciones de accesibilidad facilitan el uso de los controles de Ajustes.'],
  ['fix', /fix .*?tray pin tip (?:animation )?alignment/i,
    'The guide now points more accurately to the tray icon.',
    'La guía señala con más precisión el icono de la bandeja.'],
  ['fix', /fix .*?(?:tab separator|tab divider)|keep the tab separator visible/i,
    'The separator between tabs remains visible.',
    'El separador entre pestañas se mantiene visible.'],
  ['fix', /(?:update-notice.*unclipped drop shadow|fix .*update.notice.*shadow clipping)/i,
    'The update window shows its full shadow at the edges.',
    'La ventana de actualización muestra la sombra completa en los bordes.'],
  ['improvement', /(?:use escape for the settings panel|settings.*escape handling)/i,
    'You can close Settings with Escape.',
    'Puedes cerrar Ajustes con la tecla Esc.'],
  ['improvement', /(?:compact .*header.*narrow|extend compact header.*narrow)/i,
    'The compact header adapts as you make the window narrower.',
    'La cabecera compacta se adapta al reducir el ancho de la ventana.'],
  ['improvement', /(?:settings sidebar (?:text|label)|settings page title|settings text hierarchy)/i,
    'The text in Settings uses more consistent sizes.',
    'Los textos de Ajustes usan tamaños más uniformes.'],
  ['improvement', /(?:settings groups|long appearance settings).*?(?:collaps|expand)|collapse long appearance settings/i,
    'You can collapse long sections in Settings to reach the next option more quickly.',
    'Puedes contraer secciones largas de Ajustes para llegar antes a la siguiente opción.'],
  ['fix', /fix .*?(?:help flyout|submenu) .*?(?:clipp|visible)|keep the more help flyout above the footer/i,
    'The Help submenu stays clear of the footer.',
    'El submenú de Ayuda ya no se solapa con el pie del menú.'],
  ['security', /open external urls without a shell/i,
    'The app opens external links without passing them through a command shell.',
    'La aplicación abre enlaces externos sin pasar por un intérprete de comandos.'],
  ['security', /validate editor and target in open_with/i,
    'The app checks both the editor and the file before opening a document in another program.',
    'La aplicación comprueba el editor y el archivo antes de abrir un documento con otro programa.'],
  ['security', /scope the opener capability/i,
    'The app limits which external resources it can open.',
    'La aplicación limita los recursos externos que puede abrir.'],
  ['security', /override plist .*GHSA/i,
    'A library update addresses a security issue in property list processing.',
    'Una actualización de la biblioteca corrige un problema de seguridad al procesar listas de propiedades.'],
  ['feature', /add smooth scrolling, unsaved merge tab/i,
    'Scrolling is smoother, and a dot marks a merged PDF with unsaved changes.',
    'El desplazamiento es más fluido y un punto identifica el PDF combinado que tiene cambios sin guardar.'],
  ['fix', /restore F4 tooltip/i,
    'The tooltip announces the F4 shortcut again.',
    'La ayuda emergente vuelve a anunciar el atajo F4.'],
  ['fix', /fix rotate icons/i,
    'The rotation buttons show the correct icons.',
    'Los botones de rotación muestran los iconos correctos.'],
  ['improvement', /move language to general/i,
    'The language selector is now in General in Settings.',
    'El selector de idioma se encuentra en la sección General de Ajustes.'],
  ['improvement', /(?:send|apply|reapply) language changes to every open/i,
    'Changing the language updates all open windows without restarting the app.',
    'Al cambiar de idioma se actualizan todas las ventanas abiertas sin tener que reiniciar la aplicación.'],
  ['fix', /fix .*tray menu.*flicker|stop .*tray menu flicker/i,
    'The tray menu no longer flickers when you open it.',
    'El menú de la bandeja deja de parpadear al abrirlo.'],
  ['fix', /fix .*capture offset/i,
    'Screen captures now start at the selected position.',
    'Las capturas de pantalla empiezan en la posición seleccionada.'],
  ['fix', /fix .*titlebar .*clipping/i,
    'The app icon fits inside the title bar without being cut off.',
    'El icono de la aplicación cabe en la barra de título sin quedar recortado.'],
  ['feature', /(?:persist collapsible settings|remember collapsed .*sections)/i,
    'Settings remembers which sections you collapsed when you open it again.',
    'Al volver a abrir Ajustes, las secciones que contrajiste siguen cerradas.'],
  ['fix', /fix maximize flicker/i,
    'The window redraws more smoothly when you maximize it.',
    'La ventana se redibuja con más fluidez al maximizarla.'],
  ['improvement', /(?:tray pin tip from the tray menu)/i,
    'Open the tray icon pinning guide again from the tray menu.',
    'Puedes volver a abrir la guía para fijar el icono desde el menú de la bandeja.'],
  ['improvement', /(?:compact the onboarding|dim dialogs behind a modal)/i,
    'A dimmed background makes the active dialog easier to identify during setup.',
    'Durante la configuración, el fondo atenuado permite identificar mejor el diálogo activo.'],
  ['security', /(?:guard launch-app|restrict launch-app)/i,
    'Only the shelf can start another app through the launch command.',
    'Solo el estante puede iniciar otra aplicación con el comando de apertura.'],
  ['security', /(?:require .*sha-256.*updates|require .*digest for updates)/i,
    'The updater checks the download against the published digest before installation.',
    'El actualizador comprueba la descarga con el resumen publicado antes de instalarla.'],

  ['feature', /merge page ranges.*(?:drag|reorder)/i,
    'You can choose page ranges and drag files into the order you want before merging PDFs.',
    'Puedes elegir intervalos de páginas y arrastrar los archivos para ordenarlos antes de combinar los PDF.'],
  ['feature', /add (?:a )?PDF merge dialog.*Explorer/i,
    'You can start a PDF merge directly from the File Explorer context menu.',
    'Puedes empezar a combinar archivos PDF desde el menú contextual del Explorador de archivos.'],
  ['improvement', /persist merge dialog preferences/i,
    'The merge dialog remembers your preferences the next time you open it.',
    'El diálogo de combinación recuerda tus preferencias la próxima vez que lo abres.'],
  ['improvement', /localized tooltips for merge/i,
    'Hover over the icons in each merge row to see what they do in your language.',
    'Pasa el puntero sobre los iconos de cada fila de la combinación para ver su función en tu idioma.'],
  ['feature', /export articles to PDF/i,
    'You can save an article as a PDF directly from the reader.',
    'Puedes guardar un artículo en PDF directamente desde el lector.'],
  ['feature', /pinning favorite articles/i,
    'You can pin articles to keep them at the top of Favorites.',
    'Fija artículos para mantenerlos al principio de Favoritos.'],
  ['feature', /retry batch progress.*history filters/i,
    'Operation history offers more filters and lets you track retries across a batch.',
    'El historial de operaciones ofrece más filtros y permite seguir los reintentos de un lote.'],
  ['fix', /fix operations center retry/i,
    'Retrying operations and controlling jobs works more reliably in the operations center.',
    'El centro de operaciones gestiona mejor los reintentos y el control de las tareas.'],
  ['fix', /focus in the note list/i,
    'Keyboard navigation keeps focus in the list of notes.',
    'Al desplazarte con el teclado, el foco se mantiene en la lista de notas.'],
  ['feature', /context menus with Shift\+F10/i,
    'Press Shift+F10 to open the context menu from the keyboard.',
    'Pulsa Mayús+F10 para abrir el menú contextual con el teclado.'],
  ['feature', /installer startup option/i,
    'You can choose whether the app starts with Windows during installation.',
    'Durante la instalación puedes elegir si la aplicación se inicia con Windows.'],
  ['improvement', /personalize CyberBot greetings/i,
    'CyberBot personalizes greetings and spaces out mentions of your name.',
    'CyberBot personaliza el saludo y deja más tiempo entre las menciones de tu nombre.'],
  ['improvement', /expand CyberBot (?:dialogue|dialog)/i,
    'CyberBot has more responses and adjusts when it speaks as you move it or leave it idle.',
    'CyberBot tiene más respuestas y ajusta cuándo habla al moverlo o dejarlo en reposo.'],
  ['fix', /prevent compact title flicker/i,
    'The compact title stays steady when you resize the window.',
    'El título compacto deja de parpadear al cambiar el tamaño de la ventana.'],
  ['improvement', /compact app title only when/i,
    'Compact mode shows the app title when there is room for it.',
    'El modo compacto muestra el nombre de la aplicación cuando hay espacio.'],
  ['feature', /dedicated About view/i,
    'The new About view brings together diagnostics and the other CyberGems apps.',
    'La nueva vista Acerca de reúne los datos de diagnóstico y las demás aplicaciones de CyberGems.'],
  ['fix', /volume thumb at zero/i,
    'The volume slider moves to zero when audio is muted or unavailable.',
    'El control de volumen vuelve a cero cuando el sonido está silenciado o no hay audio disponible.'],
  ['fix', /(?:restore settings focus.*escape|one escape layer)/i,
    'Escape closes one level at a time in Settings and keyboard focus returns to the previous control.',
    'En Ajustes, Esc cierra un nivel cada vez y el foco vuelve al control anterior.'],
  ['fix', /(?:stop .*tray menu flicker|fix .*tray menu flyouts|tray menu.*jumping screens)/i,
    'The tray menu and its submenus stay anchored when you open them across multiple displays.',
    'El menú de la bandeja y sus submenús se mantienen en su sitio al usar varias pantallas.'],
  ['fix', /(?:keep .*help flyout|disarm .*flyout close timer)/i,
    'The Help submenu stays open as you move the pointer into it.',
    'El submenú de Ayuda permanece abierto mientras mueves el puntero hacia él.'],
  ['feature', /(?:add copy diagnostic (?:info|data)|enable copying diagnostics)/i,
    'You can copy diagnostic information to share when reporting a problem.',
    'Puedes copiar la información de diagnóstico para compartirla al informar de un problema.'],
  ['feature', /(?:more (?:from|by) CyberGems|suite (?:sub)?menu|tray: .*suite catalog|suite\.json catalog|suite catalog from)/i,
    'You can browse other CyberGems apps from the tray menu.',
    'Puedes consultar otras aplicaciones de CyberGems desde el menú de la bandeja.'],
  ['feature', /(?:add settings search|add search to settings)/i,
    'A search field in Settings helps you find the option you need.',
    'Un buscador en Ajustes te ayuda a encontrar la opción que necesitas.'],
  ['feature', /add searchable keyboard shortcuts/i,
    'You can search the shortcut guide to find a keyboard command.',
    'Puedes buscar un comando de teclado en la guía de atajos.'],
  ['feature', /(?:add .*toolbar overflow menu)/i,
    'When the toolbar runs out of space, you can reach the remaining actions in a menu.',
    'Cuando falta espacio en la barra de herramientas, puedes acceder a las demás acciones desde un menú.'],
  ['fix', /(?:scroll trail|settings.*scroll artifact)/i,
    'Scrolling through Settings no longer leaves traces of previous rows on screen.',
    'Al desplazarte por Ajustes ya no quedan rastros de las filas anteriores en pantalla.'],
  ['fix', /confirm saves before/i,
    'Settings waits for confirmation before showing that a change was saved.',
    'Ajustes espera la confirmación antes de indicar que se ha guardado un cambio.'],
  ['improvement', /(?:settings search|search indexing|index settings|settings.*search.*(?:keyboard|layout))/i,
    'Searching Settings makes it easier to locate matching controls and their labels.',
    'La búsqueda de Ajustes facilita localizar los controles y sus etiquetas.'],
  ['improvement', /(?:settings (?:panel layout|rows|text scale|layout|controls|text size)|redesign settings dialog|settings section headers)/i,
    'The layout and spacing in Settings make related options easier to scan.',
    'La distribución y el espaciado de Ajustes ayudan a localizar las opciones relacionadas.'],
  ['improvement', /(?:align|normalize|standardize|unify|polish|complete|localize|organize|reorder|match).*\bHelp (?:menus?|labels?|submenus?|flyouts?)|\bHelp menus? (?:with|to) .*standard/i,
    'Help commands are easier to find in the same place across menus.',
    'Los comandos de Ayuda mantienen nombres y posiciones más uniformes entre menús.'],
  ['improvement', /(?:rename .*quick setup|use .*quick setup (?:label|wording)|rename .*welcome guide to quick setup)/i,
    'The welcome guide now appears as Quick setup.',
    'La guía de bienvenida ahora se llama Configuración rápida.'],
  ['improvement', /(?:white ink .*tray pin tip|polish tray pin tip|tray pin tip.*contrast)/i,
    'The tray icon pinning guide is easier to read and follow.',
    'La guía para fijar el icono en la bandeja resulta más fácil de seguir.'],
  ['improvement', /(?:theme.*tint|tint.*picker|accent (?:set|tints?|picker)|ten-tint)/i,
    'You can see your chosen accent color more clearly when switching themes.',
    'Al cambiar de tema se distingue mejor el color de acento que elegiste.'],
  ['improvement', /(?:adaptive branding|theme-aware brand|brand.*(?:contrast|tint)|icon contrast|adaptive (?:logo|icon))/i,
    'The app branding adapts to the active theme for better contrast.',
    'La imagen de la aplicación se adapta al tema activo para mejorar el contraste.'],
  ['improvement', /(?:enter and esc|key.hint chip|key hints.*notice)/i,
    'Buttons show which keys you can use to confirm or dismiss a dialog.',
    'Los botones indican qué teclas puedes usar para confirmar o cerrar un diálogo.'],
  ['fix', /(?:every release highlight|all release highlights|all update highlights)/i,
    'The update notice shows the complete list of highlights again.',
    'El aviso de actualización vuelve a mostrar todas las novedades.'],
  ['improvement', /(?:identify .*update notice|update.notice.*identify|update notice title)/i,
    'The update notice names the app so you can tell which update is available.',
    'El aviso de actualización identifica la aplicación que tiene una versión disponible.'],
  ['improvement', /(?:update checks through about|open about and check in place)/i,
    'You can follow the progress of an update check in the About window.',
    'Puedes seguir la búsqueda de actualizaciones en la ventana Acerca de.'],
  ['improvement', /enable update notifications by default/i,
    'Update notifications are enabled by default.',
    'Las notificaciones de actualización están activadas de forma predeterminada.'],
  ['security', /sandbox .*thumbnail/i,
    'Thumbnail previews run in an isolated frame to limit access to the rest of the app.',
    'Las miniaturas se cargan en un marco aislado para limitar el acceso al resto de la aplicación.'],
  ['security', /(?:set sandbox: true on every browserwindow|sandbox all windows)/i,
    'App windows now run in a sandbox with restricted access to system resources.',
    'Las ventanas de la aplicación se ejecutan en un entorno aislado con acceso limitado a los recursos del sistema.'],
  ['maintenance', /(?:bump |update |upgrade )(?:Vortice\.|.*dependencies$)/i,
    'This maintenance update refreshes the libraries the app uses.',
    'Esta actualización de mantenimiento renueva las bibliotecas que usa la aplicación.'],
  ['docs', /^(?:document |docs: ).*(?:system requirements|system specs)/i,
    'The documentation lists the system requirements to check before installation.',
    'La documentación recoge los requisitos del sistema que conviene comprobar antes de instalar.'],
];

// Avoid treating a translated topic label as a translation of an arbitrary subject.
function matchOutcome(commit) {
  const subject = commit.subject.trim();
  if (/\b(?:no longer|won't|does not|do not|don't|never|not yet|without adding|remove support|revert|disable|back out|roll back|undo|fails to|failed to)\b/i.test(subject)) return null;
  if (commit.kind === 'breaking') return null;
  if (/^(?:test|ci|chore|build|refactor)(?:\([^)]*\))?:/i.test(subject)) return null;
  if (/\b(?:e2e|smoke checks?|snapshots?|screenshots?|probes?|unit tests?|test coverage|readme|workflow|smoke test|checkers?|visual audit)\b/i.test(subject)) return null;
  for (const [category, pattern, english, spanish] of outcomes) {
    if (commit.kind === 'security' && category !== 'security') continue;
    if (category === 'maintenance' && commit.kind !== 'maintenance') continue;
    if (['docs','maintenance','tests'].includes(commit.kind) && commit.kind !== category) continue;
    if (category==='docs' && commit.kind!=='docs') continue;
    if (pattern.test(subject)) return {category, english, spanish};
  }
  return null;
}

const evidenceNotes = new Map([
  ['drag_icon', ['improvement', 'The tray tutorial shows the dragged icon without a colored highlight behind it.', 'El tutorial de la bandeja muestra el icono que se arrastra sin el resaltado de color detrás.']],
  ['redo_pages', ['improvement', 'You can also press Ctrl+Y to redo page edits.', 'También puedes pulsar Ctrl+Y para rehacer cambios en las páginas.']],
  ['casing', ['improvement', 'Settings labels keep their original capitalization.', 'Las etiquetas de configuración conservan sus mayúsculas y minúsculas originales.']],
  ['accessibility', ['improvement', 'Assistive technologies receive more information about menu controls.', 'Las tecnologías de asistencia reciben más información sobre los controles del menú.']],
  ['installer', ['improvement', 'The installer places the shortcut directly in the Start menu.', 'El instalador coloca el acceso directo en la raíz del menú Inicio.']],
  ['shadow', ['fix', 'The tray pinning tip shows its full shadow.', 'El aviso para fijar el icono en la bandeja muestra la sombra completa.']],
  ['notices', ['fix', 'Update notes hide the installation notice even when its heading uses a different icon.', 'Las notas de actualización ocultan el aviso de instalación aunque cambie el icono del encabezado.']],
  ['sidebar', ['fix', 'The sidebar reappears when you widen the window.', 'La barra lateral vuelve a aparecer al ensanchar la ventana.']],
  ['onboarding', ['fix', 'The automatic tray pinning tip waits until you finish setup.', 'El aviso automático para fijar el icono en la bandeja espera a que termines la configuración.']],
  ['star', ['improvement', 'The GitHub star action has moved within the menu.', 'La opción de dar una estrella en GitHub ha cambiado de posición en el menú.']]
]);

const partialNotes = new Map([
  ['tray_locale', ['The tray menu now identifies Brazilian Portuguese as pt-BR for assistive technology.', 'El menú de la bandeja ahora identifica el portugués de Brasil como pt-BR para las tecnologías de asistencia.']],
  ['fuchsia_tint', ['The pink tint now uses fuchsia tones in dark and light themes.', 'El tinte rosa ahora usa tonos fucsia en los temas oscuro y claro.']],
  ['help_anchor', ['The Help submenu now opens relative to the edge of the More menu instead of the inner row.', 'El submenú de Ayuda ahora se posiciona respecto al borde del menú Más en lugar de la fila interior.']],
  ['tray_star_order', ['In the tray Help menu, the GitHub star action now appears just above Website.', 'En el menú Ayuda de la bandeja, la opción de dar una estrella en GitHub ahora aparece justo encima de Sitio web.']],
  ['save_pulse', ['The separator briefly pulses when settings finish saving if animations are enabled.', 'El separador emite un breve pulso al terminar de guardar los ajustes si las animaciones están habilitadas.']],
  ['first_use_help', ['In Statistics, the help beside the start date explains when you first opened the app on this device.', 'En Estadísticas, la ayuda junto a la fecha de inicio aclara que corresponde a la primera vez que abriste la aplicación en este dispositivo.']],
  ['current_step', ['The welcome guide identifies the current step for screen readers.', 'La guía de inicio identifica el paso actual para los lectores de pantalla.']],
  ['medium_grid', ['At intermediate window widths, Settings shows themes and lock levels in two columns and stacks data actions vertically.', 'En ventanas de ancho intermedio, Configuración muestra los temas y los niveles de bloqueo en dos columnas y apila las acciones de datos.']],
  ['loading_routes', ['A loading screen can appear while Settings, About or the image viewer opens.', 'Puede aparecer una pantalla de carga mientras se abre Configuración, Acerca de o el visor de imágenes.']],
  ['preloader_reuse', ['The app can reuse the loading window when opening Settings, About or the image viewer.', 'La aplicación puede reutilizar la ventana de carga al abrir Configuración, Acerca de o el visor de imágenes.']],
  ['preloader_ready', ['The app prepares the loading window when the main interface is ready.', 'La aplicación prepara la ventana de carga cuando la interfaz principal está lista.']],

  ['pin_origin_icon', ['The tray pinning guide also shows the app icon at the starting point of the animation.', 'La guía para fijar el icono en la bandeja también muestra el icono de la aplicación en el punto de partida de la animación.']],
  ['theme_labels', ['Theme names on the selection cards are slightly larger.', 'Los nombres de los temas se ven un poco más grandes en las tarjetas de selección.']],
  ['website_diamond', ['In the tray menu, a diamond replaces the globe next to the website link.', 'En el menú de la bandeja, un diamante sustituye al globo junto al enlace al sitio web.']],
  ['shortcut_search_line', ['In the shortcuts panel, a line unfolds under the search field when it receives focus.', 'En el panel de atajos, una línea se despliega bajo el buscador cuando recibe el foco.']],

  ['restore_maximized', ['When you restore a window minimized while maximized, it returns to its maximized size.', 'Si minimizas una ventana maximizada, vuelve a estar maximizada al restaurarla.']],
  ['donate_color', ['The Donate heart in the tray menu stays red when you hover over it.', 'El corazón de Donar en el menú de la bandeja se mantiene rojo al pasar el puntero.']],
  ['preload_windows', ['A loading screen appears while Settings or About opens.', 'Aparece una pantalla de carga mientras se abre Configuración o Acerca de.']],
  ['static_message', ['With reduced motion enabled, CyberBot displays its message in fixed lines instead of scrolling it.', 'Con el movimiento reducido activado, CyberBot muestra el mensaje en líneas fijas en lugar de desplazarlo.']],
  ['light_card_shadows', ['Shortcut cards have softer shadows in the light theme, including on hover.', 'En el tema claro, las tarjetas de accesos directos tienen sombras más suaves, también al pasar el puntero.']],
  ['tip_shadow_space', ['The tip for pinning the tray icon leaves more room around the card for its shadow.', 'El aviso para fijar el icono en la bandeja deja más espacio alrededor de la tarjeta para la sombra.']],

  ['extract_shortcut', ['Press Ctrl+E to open the page extraction dialog.', 'Pulsa Ctrl+E para abrir el diálogo de extracción de páginas.']],
  ['zoom_banner', ['The zoom indicator fades in and keeps its width as the percentage changes.', 'El indicador de zoom aparece gradualmente y mantiene su ancho al cambiar el porcentaje.']],
  ['shortcut_focus', ['An underline marks the search field when it has focus in Keyboard Shortcuts.', 'En Atajos de teclado, una línea bajo el campo de búsqueda indica que tiene el foco.']],
  ['update_success', ['In About, a check mark highlights the message that the app is up to date.', 'En Acerca de, una marca de verificación destaca el aviso de que la aplicación está al día.']],
  ['about_loading', ['A loading screen appears while the About window opens.', 'Aparece una pantalla de carga mientras se abre la ventana Acerca de.']],

  ['page_feedback', ['A brief message over the document confirms when you rotate, delete or move a page.', 'Un aviso breve sobre el documento confirma cuándo se gira, elimina o mueve una página.']],
  ['login_underline', ['An underline shows which sign-in field has keyboard focus.', 'Una línea indica qué campo de acceso tiene el foco del teclado.']],
  ['settings_motion', ['CyberBot can animate its move when you open or close Settings. The animation respects reduced motion.', 'CyberBot puede cambiar de posición con una animación al abrir o cerrar Configuración. La animación respeta la preferencia de reducir el movimiento.']],
  ['protected_status', ['The app explains why some actions are unavailable for protected Windows processes.', 'La aplicación explica por qué algunas acciones no están disponibles para procesos protegidos de Windows.']],
  ['tray_logo', ['The tray menu uses the CyberGems logo in place of the generic gem icon.', 'El menú de la bandeja usa el logotipo de CyberGems en lugar del icono genérico de gema.']],
  ['tint_row', ['The ten accent colors appear in a single row in Settings.', 'Los diez colores de acento aparecen en una sola fila en Configuración.']],
  ['shortcut_columns', ['In narrow windows, the three keyboard shortcut sections stack in a single column.', 'En ventanas estrechas, las tres secciones de atajos de teclado se apilan en una columna.']],

  ['settings_wheel', ['The mouse wheel scrolls Settings directly without a glide animation.', 'La rueda del ratón desplaza directamente el contenido de Configuración, sin animación de inercia.']],
  ['annotation_copy', ['The welcome guide clarifies that bookmarks are stored in local annotations.', 'La guía de bienvenida aclara que los marcadores se guardan en las anotaciones locales.']],
  ['default_label', ['The button for choosing the default PDF reader now has a shorter label.', 'El botón para elegir el lector de PDF predeterminado tiene un texto más corto.']],
  ['pin_window', ['The guide to pinning the tray icon opens in a separate window.', 'La guía para fijar el icono en la bandeja se abre en una ventana independiente.']],
  ['general_groups', ['Headings group related options in General settings.', 'Los encabezados agrupan opciones relacionadas en la configuración general.']],
  ['settings_explanations', ['Settings adds explanations for accent intensity, the editor and floating notes.', 'Configuración añade explicaciones sobre la intensidad del color de acento, el editor y las notas flotantes.']],
  ['tray_preference', ['Choose in Settings whether the tray menu recommends other apps.', 'Elige en Configuración si el menú de la bandeja recomienda otras aplicaciones.']],
  ['launcher_hints', ['Settings explains the interface language, global shortcut and launch screen options.', 'Configuración explica las opciones de idioma, atajo global y pantalla de apertura.']],
  ['article_menu', ['Pressing Down Arrow inside a menu no longer changes the selected article.', 'Al pulsar la flecha abajo dentro de un menú se mantiene seleccionado el mismo artículo.']],

  ['cumulative_words', ['With usage statistics enabled, the word counter tracks words written over time.', 'Con las estadísticas de uso activadas, el contador acumula las palabras escritas a lo largo del tiempo.']],
  ['save_error', ['You see a warning in Settings if a change cannot be saved.', 'Configuración muestra un aviso si no se puede guardar un cambio.']],
  ['automatic_pin_tip', ['Opening and closing the tray pinning tutorial manually leaves your automatic reminder preference unchanged.', 'Si abres manualmente el tutorial para fijar el icono en la bandeja y lo cierras, se mantiene tu preferencia de avisos automáticos.']],
  ['preview_border', ['The selected theme card uses its preview color for the border.', 'El borde del tema seleccionado usa el color de su vista previa.']],
  ['settings_hints', ['Settings includes hints for the theme and article tabs.', 'Configuración incluye pistas para el tema y las pestañas de artículos.']],
  ['windows_sessions', ['The single-instance check spans Windows sessions, separately for installed and portable copies.', 'El control de instancia única abarca las sesiones de Windows y distingue la edición instalada de la portátil.']],
  ['suite_visibility', ['The tray menu respects your preference for showing app recommendations.', 'El menú de la bandeja respeta tu preferencia sobre las recomendaciones de aplicaciones.']],
  ['definition_entities', ['Wiktionary definitions decode HTML entities and omit embedded style blocks.', 'Las definiciones de Wiktionary muestran los caracteres de las entidades HTML y omiten los bloques de estilo.']],
  ['narrow_flyout', ['When space is tight, the tray submenu opens over the menu card.', 'Cuando falta espacio lateral, el submenú de la bandeja se abre sobre la tarjeta del menú.']],

  ['section_intro', ['Each settings section has a title and a short description.', 'Cada sección de configuración tiene un título y una breve descripción.']],
  ['localized_tips', ['Changing the language dismisses open tooltips in the previous language.', 'Al cambiar de idioma se cierran las ayudas emergentes que seguían en el idioma anterior.']],
  ['tray_shortcuts', ['Open keyboard shortcuts from the Help menu in the system tray.', 'Abre los atajos de teclado desde el menú Ayuda de la bandeja del sistema.']],
  ['launch_label', ['The startup lock label tells you whether you will need a PIN or a password.', 'La opción de bloqueo al iniciar indica si se pedirá un PIN o una contraseña.']],
  ['visible_tabs', ['Use Home and End to reach the first and last visible settings tabs.', 'Usa Inicio y Fin para ir a la primera y la última pestaña visible de configuración.']],
  ['theme_arrows', ['Use the arrow keys to choose a theme in Settings.', 'Usa las flechas del teclado para elegir un tema en Configuración.']],
  ['settings_shortcuts', ['Open the keyboard shortcuts list from Settings.', 'Abre la lista de atajos de teclado desde Configuración.']],
  ['help_flyout', ['In the More menu, press Right Arrow on Help to open its side panel.', 'En el menú Más, pulsa la flecha derecha sobre Ayuda para abrir su panel lateral.']],
  ['help_return', ['Press Left Arrow in the Help panel to return focus to Help.', 'Pulsa la flecha izquierda en el panel de Ayuda para devolver el foco a Ayuda.']],
  ['fit_mode', ['Switch fit modes from the footer.', 'Cambia el modo de ajuste desde el pie de la ventana.']],
  ['zoom_tip', ['See the zoom percentage as you drag the slider.', 'Consulta el porcentaje de zoom mientras arrastras el control deslizante.']],
  ['zoom_slider', ['Adjust zoom with the slider in the status bar.', 'Ajusta el zoom con el control deslizante de la barra de estado.']],
  ['invert_pages', ['Invert the page selection before extracting pages.', 'Invierte la selección de páginas antes de extraerlas.']],
  ['page_presets', ['Choose a preset range in the page extraction dialog.', 'Elige un intervalo predefinido en el diálogo de extracción de páginas.']],
  ['extract_pages', ['Extract selected pages into a separate PDF.', 'Extrae las páginas seleccionadas en un PDF independiente.']],
  ['reorder_pages', ['Drag thumbnails to reorder pages and save the new order.', 'Arrastra las miniaturas para reordenar las páginas y guarda el nuevo orden.']],
  ['unsaved_close', ['When closing a modified document, choose whether to save, discard changes or cancel.', 'Al cerrar un documento modificado, puedes guardar, descartar los cambios o cancelar.']],
  ['preview_cleanup', ['The preview pane releases temporary PDF and media files when you switch items.', 'El panel de vista previa libera los archivos temporales de PDF y multimedia al cambiar de elemento.']],
  ['folder_scan', ['Folder size calculations indicate when the scan is incomplete.', 'El cálculo del tamaño de una carpeta indica si la exploración quedó incompleta.']],
  ['shortcut_status', ['Settings show the registration status of lookup and search shortcuts.', 'La configuración muestra el estado de registro de los atajos de consulta y búsqueda.']],
  ['translated_errors', ['Lookup errors use translated messages.', 'Los errores de consulta muestran mensajes traducidos.']]
]);

// Combine only when both effects occur in the same app and release range.
const combinedNotes = [
  ['general_groups', 'settings_explanations', [
    'Headings group related options in General settings, and short descriptions explain accent intensity, the editor and floating notes.',
    'La configuración general agrupa opciones bajo encabezados y otras secciones explican la intensidad del color de acento, el editor y las notas flotantes.'
  ]],
  ['help_flyout', 'help_return', [
    'In the More menu, press Right Arrow on Help to open its side panel and Left Arrow to return to Help.',
    'En el menú Más, pulsa la flecha derecha sobre Ayuda para abrir su panel lateral y la izquierda para volver a Ayuda.'
  ]]
];

function groupPartialDrafts(mixed) {
  const sources = new Map();
  for (const {commit,partial} of mixed) {
    for (const note of partial) {
      if (!sources.has(note)) sources.set(note,new Map());
      sources.get(note).set(commit.sha,commit);
    }
  }
  // A follow-up may fall after the last tag. Only describe the effects in this range.
  const loading = ['loading_routes','preloader_reuse','preloader_ready'].map(key=>partialNotes.get(key));
  const present = loading.filter(note=>sources.has(note));
  if (present.length > 1) {
    const linked = new Map();
    for (const note of present) {
      for (const [sha,commit] of sources.get(note)) linked.set(sha,commit);
      sources.delete(note);
    }
    const [screen, reuse, ready] = loading;
    let note = present.includes(screen) ? screen : reuse;
    if (present.includes(ready)) {
      note = present.includes(screen)
        ? ['When opening Settings, About or the image viewer, you may see a loading screen prepared after the main interface is ready.', 'Al abrir Configuración, Acerca de o el visor de imágenes, puede aparecer una pantalla de carga que la aplicación prepara cuando la interfaz principal está lista.']
        : ['The app prepares a reusable loading window when the main interface is ready.', 'La aplicación prepara una ventana de carga reutilizable cuando la interfaz principal está lista.'];
    }
    sources.set(note,linked);
  }
  for (const [left,right,combined] of combinedNotes) {
    const a = partialNotes.get(left), b = partialNotes.get(right);
    if (!sources.has(a) || !sources.has(b)) continue;
    sources.set(combined,new Map([...sources.get(a),...sources.get(b)]));
    sources.delete(a);
    sources.delete(b);
  }
  return sources;
}

function draftDecision(c) {
  if (c.impact!=='user') return {note:c.kind==='docs' ? matchOutcome(c) : null};
  if (c.kind==='breaking' || c.kind==='security') return {note:matchOutcome(c)};
  if (c.draft_signal==='formatting') return {audit:'Line wrapping / Ajuste de líneas'};
  if (c.draft_signal==='empty') return {audit:'Empty commit / Commit vacío'};
  if (c.draft_signal==='support') return {audit:'Support files / Archivos auxiliares'};
  if (c.draft_signal==='cancelled') return {audit:'No net change / Sin cambio neto'};
  if (Array.isArray(c.partial_outcomes)) {
    const partial = [...new Set(c.partial_outcomes)].map(key=>partialNotes.get(key)).filter(Boolean);
    if (partial.length) return {partial};
  }
  const evidence = evidenceNotes.get(c.draft_signal);
  if (!evidence) return {note:matchOutcome(c)};
  const [category,english,spanish] = evidence;
  return {note:{category,english,spanish}};
}

function needsWording(c) {
  const {note,audit,partial} = draftDecision(c);
  return c.impact==='user' && !note && !audit;
}

// Indexes follow HIGHLIGHT_GROUPS in check_release_notes.py. Both languages
// are rendered from the same ordered list so H1..Hn refer to the same changes.
function buildReleaseDraft(apps, publicOnly, labels, hints) {
  const order = ['feature','improvement','fix','security','maintenance','docs'];
  const lines = ['# Release notes draft / Borrador de notas de publicación','',
    '> **EN** · This draft uses commit subjects and selected diff patterns. Treat the original messages as evidence only. Verify each suggested outcome in the diff and write the missing items in English and Spanish.',
    '>',
    '> **ES** · Este borrador usa los asuntos de los commits y patrones de los cambios de código. Usa los mensajes originales solo como evidencia. Comprueba cada propuesta en el diff y redacta los cambios pendientes en inglés y español.','',
    'Check each tag range and version. Split mixed commits across highlights when necessary.',
    'Comprueba el intervalo y la versión de cada aplicación. Reparte los commits mixtos entre varias viñetas cuando sea necesario.','',
    'Copy the summaries and highlights into the original template. Keep its summary markers, installation instructions and download links. Exclude the audit from the release.',
    '',
    'Copia los resúmenes y las novedades en la plantilla original. Conserva sus marcadores de resumen, las instrucciones de instalación y los enlaces de descarga. Excluye la auditoría de la publicación.',''];
  const escape = value => String(value).replace(/[\r\n\t]+/g,' ').replace(/&/g,'&amp;').replace(/[\\`*_{}\[\]()<>#!|~@]/g,'\\$&');
  const count = text => (text.match(/[\p{L}\p{N}_’'-]+/gu)||[]).length;
  for (const app of apps) {
    const commits = (app.commits || []).filter(c=>!publicOnly || c.impact==='user');
    if (!app.total || (publicOnly && !commits.length)) continue;
    // Merge repeated outcomes while keeping every source in the coverage ledger.
    const reviewText = c => {
      const hint = hints[c.reason || c.verify] || (c.kind==='security' ? hints.security :
        c.kind==='breaking' ? hints.contract : c.review ? hints.ambiguous : null);
      return hint ? hint.join(' / ') : '—';
    };
    const commitUrl = c => 'https://github.com/CyberGems/'+encodeURIComponent(app.app)+'/commit/'+encodeURIComponent(c.sha);
    const groups = new Map();
    const ledger = [];
    for (const c of commits) {
      const {note,audit,partial} = draftDecision(c);
      if (note && !groups.has(note.english)) groups.set(note.english,note);
      ledger.push({commit:c,audit,partial,note:groups.get(note?.english)});
    }
    const entries = order.flatMap(key=>Array.from(groups.values()).filter(note=>note.category===key));
    const version = app.suggested_version ? escape(app.suggested_version) : '[TBD / Por confirmar]';
    const maintenanceOnly = commits.length===app.total && commits.length>0 && !entries.length && commits.every(c =>
      c.impact!=='user' && /^(?:bump |chore\(deps\): (?:bump|update) )/i.test(c.subject));
    // Choose the same evidence for both summaries, within the shared word limits.
    const summaries = {english:'', spanish:''};
    for (const entry of entries) {
      const english = (summaries.english+' '+entry.english).trim();
      const spanish = (summaries.spanish+' '+entry.spanish).trim();
      if (count(english)>45 || count(spanish)>50) continue;
      summaries.english = english;
      summaries.spanish = spanish;
      if (count(english)>=25 && count(spanish)>=20) break;
    }
    const name = escape(app.app);
    lines.push('## '+name+' '+version+' · Release Notes / Notas de publicación','');
    function language(es) {
      const pick = (english,spanish) => es ? spanish : english;
      const field = es ? 'spanish' : 'english';
      lines.push(pick("### 🚀 What's new in this release",'### 🚀 Novedades de esta versión'),'');
      const summary = summaries[field];
      if (maintenanceOnly) {
        const maintenance = pick(
          'This maintenance release updates the software libraries used by the application. It contains dependency updates only, with no new commands or options listed in the change log.',
          'Esta versión de mantenimiento actualiza las bibliotecas que usa la aplicación. El registro de cambios solo recoge actualizaciones de dependencias y no anuncia comandos ni opciones nuevas.');
        lines.push(maintenance,'');
        return count(maintenance);
      }
      if (!entries.length) {
        lines.push(pick('Review the commits below before drafting a public summary.',
          'Revisa los commits de la auditoría antes de redactar el resumen público.'),'');
        return;
      }
      lines.push(summary,'',pick('### ✨ Key Features & Highlights','### ✨ Novedades destacadas'),'');
      for (const [index,key] of order.entries()) {
        const items = entries.filter(entry=>entry.category===key);
        if (!items.length) continue;
        lines.push('**'+labels[index][Number(es)]+'**','');
        for (const note of items) lines.push('- '+note[field]);
        lines.push('');
      }
      return count(summary);
    }
    const words = language(false);
    lines.push('<details>','<summary><b>🇪🇸 Ver notas de la versión en Español</b></summary>','');
    const spanishWords = language(true);
    lines.push('</details>','','---','','### Agent audit / Auditoría del agente','',
      'Base · '+(app.has_tag ? escape(app.since) : 'No tag / Sin etiqueta')+' → '+escape(app.branch)+
      ' · '+commits.length+' / '+app.total+' commits','');
    if (!app.suggested_version || app.stale_tag || !app.has_tag) {
      lines.push('Confirm the base tag and target version. / Confirma la etiqueta base y la versión de destino.','');
    }
    if (words) lines.push('Summary / Resumen · EN '+words+' · ES '+spanishWords+' · '+entries.length+' '+(entries.length===1?'highlight / novedad':'highlights / novedades'),'');
    if (!words || words<25 || words>45 || spanishWords<20 || spanishWords>50) {
      lines.push('Revise the English summary to 25–45 words and mirror it in Spanish. / Ajusta el resumen inglés a 25–45 palabras y actualiza el español.','');
    }
    lines.push('H1, H2… follow the bullet order in both languages. Check every mapping against the diff before filling the coverage audit.',
      'H1, H2… siguen el orden de las viñetas en ambos idiomas. Comprueba cada vínculo con el diff antes de completar la auditoría de cobertura.','');
    lines.push('Run inventory, assign coverage to every user-facing commit, then run check on the rendered notes. Group related changes and omit internal work.',
      'Ejecuta inventory, asigna cobertura a cada commit visible y ejecuta check sobre las notas renderizadas. Agrupa los cambios afines y omite el trabajo interno.','');
    if (publicOnly) lines.push('Partial audit. Run inventory on the full range. / Auditoría parcial. Ejecuta inventory sobre el intervalo completo.','');
    // Keep every source reachable even when there is no safe bilingual wording.
    const pending = ledger.filter(row=>!row.note && !row.audit && row.commit.impact==='user').length;
    if (pending) lines.push('User changes awaiting wording / Cambios de usuario por redactar · '+pending,'');
    const mixed = ledger.filter(row=>row.partial);
    if (mixed.length) {
      lines.push('**Partial drafts / Borradores parciales · '+mixed.length+'**','',
        'Check the remaining changes in each diff before assigning highlight IDs.',
        'Comprueba los demás cambios de cada diff antes de asignar identificadores de novedades.','');
      for (const [[english,spanish],sources] of groupPartialDrafts(mixed)) {
        lines.push('- EN · '+english,'- ES · '+spanish);
        for (const c of sources.values()) {
          const review = reviewText(c);
          lines.push('  - ['+c.sha.slice(0,8)+']('+commitUrl(c)+')'+(review==='—' ? '' : ' · ⚠ '+review));
        }
        lines.push('');
      }
    }
    if ((app.total>=40 && entries.length<8) || (app.user>=15 && entries.length<6)) {
      lines.push('Check coverage against the full range. / Contrasta la cobertura con el intervalo completo.','');
    }
    if (app.security_count && !commits.some(c=>c.kind==='security')) {
      lines.push(hints.security.join(' / '),'');
    }
    if (app.merges) lines.push('Merge commits excluded / Fusiones excluidas · '+app.merges,'');
    if (commits.length<app.total && !publicOnly) {
      lines.push('Incomplete commit data. Refresh the report. / Faltan datos de commits. Actualiza el informe.','');
    }
    if (commits.length) {
      const categoryNames = new Map(order.map((key,i)=>[key,labels[i].join(' / ')]));
      lines.push('ID | Category / Categoría | Commit | Original subject / Asunto original | Review / Revisión',
        '--- | --- | --- | --- | ---');
      const ids = new Map(entries.map((note,i)=>[note,'H'+(i+1)]));
      for (const {commit:c,note,audit} of ledger) {
        const id = audit || ids.get(note) || (c.impact==='user' ? 'Draft / Redactar' :
          c.impact==='internal' ? 'Internal / Interno' : 'Noise / Ruido');
        const url = commitUrl(c);
        const review = reviewText(c);
        const category = categoryNames.get(note?.category || c.kind) ||
          (c.kind==='tests' ? 'Tests / Pruebas' : c.kind==='breaking' ? 'Compatibility / Compatibilidad' : 'Review / Revisar');
        lines.push(id+' | '+category+' | ['+c.sha.slice(0,8)+']('+url+') | '+escape(c.subject)+' | '+review);
      }
      lines.push('');
    }
    lines.push('---','');
  }
  return lines.join('\n');
}
