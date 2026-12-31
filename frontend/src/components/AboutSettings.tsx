import type { ReactNode } from "react";

const Link = ({ to, children }: { to: string; children: ReactNode }) =>
  <a href={to} target="_blank" rel="noreferrer">{children}</a>;

const REPOSITORY = "https://github.com/thelastlaughstandstrong/LLM-Assistant-for-Aviation-Training";

/** Facts from README.md, docs/DATA.md and docs/EVALUATION.md. Keep them in step. */
export function AboutSettings() {
  return (
    <div className="about">
      <section>
        <h3>What AeroTutor is</h3>
        <p>
          A tutoring layer for flight replays. It explains the readings on the screen and connects
          them with passages from an FAA handbook. Code produces the dashboard; the model only
          puts the readings into words.
        </p>
      </section>
      <section>
        <h3>Models</h3>
        <ul>
          <li><strong>E3, base model:</strong> Qwen3-4B without fine-tuning. The default.</li>
          <li>
            <strong>E8, aviation fine-tuned:</strong> the same model with an adapter trained on
            389 examples, 89 of them about aviation. In a small test of 24 cases it made fewer
            unsupported claims than E3, but its citations fitted less often.
          </li>
          <li>
            <strong>Vanilla Qwen:</strong> the base model with your question only. It cannot see
            the flight, and is there for comparison.
          </li>
        </ul>
      </section>
      <section>
        <h3>Data sources</h3>
        <p>
          FAA Pilot’s Handbook of Aeronautical Knowledge, Chapter 8. Flight extracts from the
          Captain dataset, GATS (NGAFID) and X-Plane 737-800 recordings, and one invented
          scenario. Some recordings were changed for training and say so.
        </p>
      </section>
      <section>
        <h3>Storage and privacy</h3>
        <p>
          The model runs on the computer that runs AeroTutor. Chats and settings are stored only
          in this browser, for this address. There are no accounts, so anyone who uses this
          browser profile can read them. The backend does not store or log your questions.
        </p>
      </section>
      <section>
        <h3>Appearance</h3>
        <p>
          The sky behind the page is drawn, and is not flight data. A cockpit photograph can
          replace it if the person who installed AeroTutor added one. Display &amp; Accessibility
          has themes, colours, contrast, text size and motion. If your system asks for reduced
          motion, AeroTutor follows it.
        </p>
      </section>
      <section>
        <h3>Limits</h3>
        <p>
          For education and simulation only. AeroTutor is not a certified aviation product and
          must not be used for real flight decisions. Answers can be wrong, and the automatic
          checks do not prove them right.
        </p>
      </section>
      <section>
        <h3>Links</h3>
        <ul>
          <li><Link to={REPOSITORY}>AeroTutor on GitHub</Link></li>
          <li><Link to="https://huggingface.co/lastlaugh/AeroTutor-Qwen3-4B-E8-GGUF">E8 adapter on Hugging Face</Link></li>
          <li><Link to="https://huggingface.co/Qwen/Qwen3-4B-GGUF">Qwen3-4B on Hugging Face</Link></li>
        </ul>
      </section>
    </div>
  );
}
