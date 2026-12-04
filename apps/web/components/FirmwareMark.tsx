import Image from "next/image";
import { firmwareMark } from "@/lib/firmware-mark";
import type { FirmwareExample } from "@/lib/api";

// A firmware's own mark (cited, jr/firmware_logo.py) or a monogram of its name. Shared by the home's flash console and
// firmware roll so both draw the same mark for the same record.
export default function FirmwareMark({ name, logo, className = "home-card-mark", sizes = "48px" }: {
  name: string;
  logo: FirmwareExample["logo"];
  className?: string;
  sizes?: string;
}) {
  const mark = firmwareMark(name, logo);
  if (mark.type === "image") {
    return (
      <span className={`${className} ${className}--image`}>
        <Image src={mark.src} alt={mark.alt} fill sizes={sizes} unoptimized={mark.unoptimized} className="home-card-img" />
      </span>
    );
  }
  if (mark.type === "emoji") {
    return <span className={`${className} ${className}--emoji`} role="img" aria-label={`${mark.label} emoji`}>{mark.text}</span>;
  }
  return <span className={`${className} ${className}--monogram`} aria-hidden="true">{mark.text}</span>;
}
