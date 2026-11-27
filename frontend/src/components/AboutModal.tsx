import { useTwinStream } from "../store/useTwinStream";

export function AboutModal() {
  const { showAbout, setShowAbout } = useTwinStream();
  if (!showAbout) return null;

  return (
    <div className="tg-modal-backdrop" onClick={() => setShowAbout(false)}>
      <div className="tg-modal" onClick={(e) => e.stopPropagation()}>
        <h2>About TwinGuard</h2>
        <p>
          This work is based on &quot;Power Transformer&quot; (
          <a
            href="https://sketchfab.com/3d-models/power-transformer-74fcc717921c47f786f1847108ba11a2"
            target="_blank"
            rel="noreferrer"
          >
            https://sketchfab.com/3d-models/power-transformer-74fcc717921c47f786f1847108ba11a2
          </a>
          ) by YodhaGameStudio (
          <a
            href="https://sketchfab.com/YodhaGameStudio"
            target="_blank"
            rel="noreferrer"
          >
            https://sketchfab.com/YodhaGameStudio
          </a>
          ) licensed under CC-BY-4.0 (
          <a
            href="http://creativecommons.org/licenses/by/4.0/"
            target="_blank"
            rel="noreferrer"
          >
            http://creativecommons.org/licenses/by/4.0/
          </a>
          ).
        </p>
        <p>
          The 3D model is a representative stock model: bushing HV/LV mapping is an
          assumption (taller = HV), with the third HV bushing procedurally instanced.
        </p>
        <button type="button" className="tg-btn" onClick={() => setShowAbout(false)}>
          Close
        </button>
      </div>
    </div>
  );
}
