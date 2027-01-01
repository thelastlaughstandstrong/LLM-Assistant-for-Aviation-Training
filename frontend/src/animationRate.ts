/** Milliseconds between two pictures of the decoration: 25 a second, like a film. */
const STEP = 40;

/** Any running animation makes the browser draw at the full rate of the screen, 60 times a second
    or more. The movements that never end are slow and do not need that. Here they advance in
    steps, all at the same moments, and the browser draws nothing in between. Their paths and
    speeds in animations.css stay the same. Short movements, such as opening a panel, keep the
    full rate. */
export function limitAnimationRate() {
  document.addEventListener("animationstart", () => {
    for (const animation of document.getAnimations()) {
      const timing = animation.effect?.getTiming();
      if (timing?.iterations !== Infinity || timing.easing !== "linear") continue; // or done already
      animation.effect!.updateTiming({ easing: `steps(${Math.round(Number(timing.duration) / STEP)})` });
      const begin = Number(animation.startTime) + timing.delay!;
      animation.startTime = Math.round(begin / STEP) * STEP - timing.delay!;
    }
  });
}
