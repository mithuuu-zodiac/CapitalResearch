import { motion } from "motion/react";

interface SubTabsProps<T extends string> {
  items: T[];
  active: T;
  onChange: (val: T) => void;
  layoutId: string;
}

export function SubTabs<T extends string>({ items, active, onChange, layoutId }: SubTabsProps<T>) {
  return (
    <div className="subtab-bar" role="tablist">
      {items.map((item) => {
        const isActive = item === active;
        return (
          <button
            key={item}
            type="button"
            role="tab"
            aria-selected={isActive}
            className={`subtab-btn ${isActive ? "subtab-btn--active" : ""}`}
            onClick={() => onChange(item)}
          >
            {item}
            {isActive && (
              <motion.span
                layoutId={layoutId}
                className="subtab-underline"
                transition={{ type: "spring", stiffness: 460, damping: 36 }}
              />
            )}
          </button>
        );
      })}
    </div>
  );
}
