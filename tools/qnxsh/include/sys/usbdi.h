#ifndef QNXSH_SYS_USBDI_H
#define QNXSH_SYS_USBDI_H
/* QNX 6.3 USB client API (io-usb, libusbdi.so.2): only what src/libcicaa/aa_usb_qnx.c uses.
 *
 * Every value and every field offset below was read from upstream 1.1.2 libcicaa.so (built
 * with QNX's own <sys/usbdi.h> from the same aa_usb_qnx.c). Addresses are in that file:
 *   aa_usb_open 0x3e168, ins() 0x3d4fc, rem() 0x3d5c4, ctl() 0x3d6a8, open_ctl() 0x3d854,
 *   aoa_switch() 0x3d9c8, open_accessory() 0x3db9c, t_send() 0x3dea4, t_recv() 0x3dfe4.
 * Bytes the code never touches are reserved padding here (__qnxsh_*): their QNX names and
 * types are NOT verified, so they are not offered. Sizes are enforced at the end. */
#include <_qnx.h>

typedef unsigned char _uint8;
typedef unsigned short _uint16;
typedef unsigned int _uint32;

/* Opaque handles: only pointers to them are used. */
struct usbd_connection;
struct usbd_device;
struct usbd_pipe;
struct usbd_urb;
struct usbd_desc_node;
struct usbd_interface_descriptor;
/* checked: only used as a pointer (usbd_device_descriptor() result cast for usbd_open_pipe):
   kept incomplete, no field is verified */
typedef struct usbd_device_descriptor usbd_device_descriptor_t;

/* checked: aa_usb_open memcpy(&any, .rodata 0x4a0e8, 20): five 32-bit 0xffffffff words,
   i.e. 20 bytes = vendor, device, dclass, subclass, protocol; ins() reads them as 32-bit
   (mov.l) at instance offsets 4, 8, 12, 16, 20 in this order (log line vid, pid, class...) */
typedef struct usbd_device_ident {
    _uint32 vendor;      /* 0 */
    _uint32 device;      /* 4 */
    _uint32 dclass;      /* 8 */
    _uint32 subclass;    /* 12 */
    _uint32 protocol;    /* 16 */
} usbd_device_ident_t;
#define USBD_CONNECT_WILDCARD 0xffffffffu

/* checked: ins() copies *in with memcpy(.., 36) into g_inst[] (stride 36); path and devno are
   unsigned bytes at 0 and 1 (mov.b + extu.b, also compared in rem()); ident at 4; config and
   iface 32-bit at 24 and 28 (mov.l in ins()); open_accessory() reads the low bytes of config,
   iface and alternate at 24, 28, 32 for usbd_interface_descriptor(). alternate is the last
   word (32..35): its width follows from the 36-byte size. Bytes 2-3: not used, not verified. */
typedef struct usbd_device_instance {
    _uint8 path;                     /* 0 */
    _uint8 devno;                    /* 1 */
    _uint8 __qnxsh_unverified_2[2];  /* 2 */
    usbd_device_ident_t ident;       /* 4 */
    _uint32 config;                  /* 24 */
    _uint32 iface;                   /* 28 */
    _uint32 alternate;               /* 32 */
} usbd_device_instance_t;            /* 36 */

/* checked: aa_usb_open memcpy(&funcs, .data 0x4c91c, 16) = {3, ins, rem, 0} (two
   R_SH_RELATIVE relocations at +4 and +8): a count then three callback slots. The third slot
   is only ever NULL here, so its signature is not declared. */
#define _USBDI_NFUNCS 3
typedef struct usbd_funcs {
    _uint32 nentries;                                                            /* 0 */
    void (*insertion)(struct usbd_connection *, usbd_device_instance_t *);       /* 4 */
    void (*removal)(struct usbd_connection *, usbd_device_instance_t *);         /* 8 */
    void *event;                     /* 12: signature not verified (only NULL is passed) */
} usbd_funcs_t;                      /* 16 */

/* checked: aa_usb_open memset(&cp, 0, 48); 16-bit stores 0x110 at +4 and 0x101 at +6,
   &any (32-bit) at +24, &funcs at +28, 16-bit 60 at +32. The source assigns vusb then vusbd,
   so vusb = USB_VERSION = 0x110 and vusbd = USBD_VERSION = 0x101 (a swapped pair of names
   would produce the same bytes, so this code cannot be wrong either way).
   Bytes 0-3, 8-23 and 34-47 are zero (memset) and not verified. */
#define USB_VERSION       0x110
#define USBD_VERSION      0x101
#define USBD_CONNECT_WAIT 60
typedef struct usbd_connect_parm {
    _uint8 __qnxsh_unverified_0[4];   /* 0 */
    _uint16 vusb;                     /* 4 */
    _uint16 vusbd;                    /* 6 */
    _uint8 __qnxsh_unverified_8[16];  /* 8 */
    usbd_device_ident_t *ident;       /* 24 */
    usbd_funcs_t *funcs;              /* 28 */
    _uint16 connect_wait;             /* 32 */
    _uint8 __qnxsh_unverified_34[14]; /* 34 */
} usbd_connect_parm_t;                /* 48 */

/* checked: aa_usb_open memset(&hi, 0, 36) before usbd_hcd_info(conn, &hi); the log passes
   hi+4 for "%.8s" (controller), the 32-bit word at +12 (capabilities) and the unsigned byte
   at +16 (ndev, mov.b + extu.b). The other bytes are not used and not verified. */
typedef struct usbd_hcd_info {
    _uint8 __qnxsh_unverified_0[4];   /* 0 */
    char controller[8];               /* 4 */
    _uint32 capabilities;             /* 12 */
    _uint8 ndev;                      /* 16 */
    _uint8 __qnxsh_unverified_17[19]; /* 17 */
} usbd_hcd_info_t;                    /* 36 */

/* Descriptors as the device sent them (USB 2.0, 9.6.6 endpoint descriptor).
   checked: open_accessory reads bEndpointAddress (byte +2), bmAttributes (byte +3) and
   wMaxPacketSize (unsigned 16-bit +4) from the usbd_parse_descriptors() result; bLength,
   bDescriptorType and bInterval are the USB layout, not used here.
   usbd_descriptors_t is a union of all descriptor kinds in QNX; only `endpoint` is declared:
   its sizeof is NOT QNX's, never allocate or copy one (only pointers from io-usb are used). */
typedef struct usbd_endpoint_descriptor {
    _uint8 bLength;            /* 0 */
    _uint8 bDescriptorType;    /* 1 */
    _uint8 bEndpointAddress;   /* 2 */
    _uint8 bmAttributes;       /* 3 */
    _uint16 wMaxPacketSize;    /* 4 */
    _uint8 bInterval;          /* 6 */
} usbd_endpoint_descriptor_t;
typedef union usbd_descriptors {
    usbd_endpoint_descriptor_t endpoint;
} usbd_descriptors_t;

/* checked: usbd_parse_descriptors(dev, root, 5, i, &node) for endpoints (USB 2.0 table 9-5);
   (bmAttributes & 3) == 2 for bulk; bEndpointAddress & 0x80 for IN (USB 2.0 9.6.6) */
#define USB_DESC_ENDPOINT 5
#define USB_ATTRIB_BULK   2
#define USB_ENDPOINT_IN   0x80

/* checked: ctl() passes rtype 0x40 = USB_TYPE_VENDOR | USB_RECIPIENT_DEVICE to
   usbd_setup_vendor. Only the sum is in the binary; the split is bmRequestType's (USB 2.0
   9.3.1: type in bits 6..5, vendor = 2; recipient in bits 4..0, device = 0). */
#define USB_TYPE_VENDOR      0x40
#define USB_RECIPIENT_DEVICE 0x00

/* checked: ctl() flags = dir_in ? 1 : 2 (negc/add #1); t_send usbd_setup_bulk(.., 2, ..);
   t_recv usbd_setup_bulk(.., 5, ..) = URB_DIR_IN | URB_SHORT_XFER_OK */
#define URB_DIR_IN        0x01
#define URB_DIR_OUT       0x02
#define URB_SHORT_XFER_OK 0x04
/* checked: t_send/t_recv pass 0xffffffff (mov #-1) as usbd_io's 5th argument (stack) */
#define USBD_TIME_INFINITY 0xffffffffu
/* checked: ctl(), t_send, t_recv: (status & 0xff000000) == 0x01000000 */
#define USBD_URB_STATUS_MASK 0xff000000u
#define USBD_STATUS_CMP      0x01000000u

/* Functions (libusbdi.so.2; upstream imports exactly these). Argument widths checked where
   the caller extends them: usbd_setup_vendor's request, value and index are zero-extended to
   16 bits (extu.w) by upstream's caller, len is a full word; usbd_io's timeout is the 5th
   (stack) word; usbd_interface_descriptor gets cfg/ifc/alt as zero-extended bytes in r5-r7
   and the node pointer on the stack; usbd_parse_descriptors(dev, root, type, index, &node). */
int usbd_connect(usbd_connect_parm_t *parm, struct usbd_connection **connection);
int usbd_disconnect(struct usbd_connection *connection);
int usbd_hcd_info(struct usbd_connection *connection, usbd_hcd_info_t *info);
int usbd_attach(struct usbd_connection *connection, usbd_device_instance_t *instance, size_t extra,
                struct usbd_device **device);
int usbd_detach(struct usbd_device *device);
usbd_device_descriptor_t *usbd_device_descriptor(struct usbd_device *device, struct usbd_desc_node **node);
struct usbd_interface_descriptor *usbd_interface_descriptor(struct usbd_device *device, _uint32 cfg, _uint32 ifc,
                                                            _uint32 alt, struct usbd_desc_node **node);
usbd_descriptors_t *usbd_parse_descriptors(struct usbd_device *device, struct usbd_desc_node *root, _uint8 type,
                                           int index, struct usbd_desc_node **node);
int usbd_open_pipe(struct usbd_device *device, usbd_descriptors_t *desc, struct usbd_pipe **pipe);
int usbd_close_pipe(struct usbd_pipe *pipe);
int usbd_abort_pipe(struct usbd_pipe *pipe);
struct usbd_urb *usbd_alloc_urb(struct usbd_urb *link);
struct usbd_urb *usbd_free_urb(struct usbd_urb *urb);
void *usbd_alloc(size_t size);
void usbd_free(void *ptr);
int usbd_setup_bulk(struct usbd_urb *urb, _uint32 flags, void *addr, _uint32 len);
int usbd_setup_vendor(struct usbd_urb *urb, _uint32 flags, _uint16 request, _uint16 rtype, _uint16 value,
                      _uint16 index, void *addr, _uint32 len);
int usbd_io(struct usbd_urb *urb, struct usbd_pipe *pipe,
            void (*func)(struct usbd_urb *, struct usbd_pipe *, void *), void *handle, _uint32 timeout);
int usbd_urb_status(struct usbd_urb *urb, _uint32 *status, _uint32 *len);

/* The build refuses a layout that differs from the evidence above. */
#define __QNXSH_USBDI_AT(t, m, o) typedef char __qnxsh_usbdi_##t##_##m[(__builtin_offsetof(t, m) == (o)) ? 1 : -1]
typedef char __qnxsh_usbdi_ident[(sizeof(usbd_device_ident_t) == 20) ? 1 : -1];
typedef char __qnxsh_usbdi_instance[(sizeof(usbd_device_instance_t) == 36) ? 1 : -1];
typedef char __qnxsh_usbdi_funcs[(sizeof(usbd_funcs_t) == 16) ? 1 : -1];
typedef char __qnxsh_usbdi_connect_parm[(sizeof(usbd_connect_parm_t) == 48) ? 1 : -1];
typedef char __qnxsh_usbdi_hcd_info[(sizeof(usbd_hcd_info_t) == 36) ? 1 : -1];
__QNXSH_USBDI_AT(usbd_device_instance_t, ident, 4);
__QNXSH_USBDI_AT(usbd_device_instance_t, config, 24);
__QNXSH_USBDI_AT(usbd_device_instance_t, iface, 28);
__QNXSH_USBDI_AT(usbd_device_instance_t, alternate, 32);
__QNXSH_USBDI_AT(usbd_connect_parm_t, vusb, 4);
__QNXSH_USBDI_AT(usbd_connect_parm_t, vusbd, 6);
__QNXSH_USBDI_AT(usbd_connect_parm_t, ident, 24);
__QNXSH_USBDI_AT(usbd_connect_parm_t, funcs, 28);
__QNXSH_USBDI_AT(usbd_connect_parm_t, connect_wait, 32);
__QNXSH_USBDI_AT(usbd_hcd_info_t, controller, 4);
__QNXSH_USBDI_AT(usbd_hcd_info_t, capabilities, 12);
__QNXSH_USBDI_AT(usbd_hcd_info_t, ndev, 16);
__QNXSH_USBDI_AT(usbd_endpoint_descriptor_t, bEndpointAddress, 2);
__QNXSH_USBDI_AT(usbd_endpoint_descriptor_t, wMaxPacketSize, 4);
#undef __QNXSH_USBDI_AT
#endif
