"use client";

import {
  useRef,
  type InputHTMLAttributes,
  type KeyboardEvent,
} from "react";
import { Search, X } from "lucide-react";

interface SearchInputProps
  extends Omit<
    InputHTMLAttributes<HTMLInputElement>,
    "value" | "onChange" | "type"
  > {
  value: string;
  onValueChange: (value: string) => void;
  onSubmit?: () => void;
  containerClassName?: string;
  inputClassName?: string;
  clearable?: boolean;
}

export default function SearchInput({
  value,
  onValueChange,
  onSubmit,
  containerClassName = "",
  inputClassName = "",
  clearable = true,
  onKeyDown,
  ...inputProps
}: SearchInputProps) {
  const inputRef = useRef<HTMLInputElement>(null);

  const handleKeyDown = (event: KeyboardEvent<HTMLInputElement>) => {
    onKeyDown?.(event);
    if (event.defaultPrevented) return;
    if (event.key === "Enter" && onSubmit) {
      event.preventDefault();
      onSubmit();
    }
  };

  return (
    <div
      className={`relative min-w-0 ${containerClassName}`.trim()}
    >
      <Search
        aria-hidden
        className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2"
        style={{ color: "var(--text-muted)" }}
      />
      <input
        {...inputProps}
        ref={inputRef}
        value={value}
        type="text"
        autoComplete="off"
        spellCheck={false}
        onChange={(event) => onValueChange(event.currentTarget.value)}
        onKeyDown={handleKeyDown}
        className={`input pl-9 ${clearable && value ? "pr-10" : ""} ${inputClassName}`.trim()}
      />
      {clearable && value ? (
        <button
          type="button"
          className="absolute right-2 top-1/2 flex h-6 w-6 -translate-y-1/2 items-center justify-center rounded-full"
          style={{ color: "var(--text-muted)" }}
          aria-label="清空搜索"
          onClick={() => {
            onValueChange("");
            inputRef.current?.focus();
          }}
        >
          <X className="h-3.5 w-3.5" />
        </button>
      ) : null}
    </div>
  );
}
